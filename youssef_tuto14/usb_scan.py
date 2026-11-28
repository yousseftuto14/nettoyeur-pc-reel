"""Scan USB / lecteurs amovibles — lecture seule, annulable, réversible.

Sécurité :
* uniquement ``DRIVE_REMOVABLE`` (ctypes ``GetDriveTypeW``) ; jamais les
  disques fixes, les lecteurs réseau, les CD/DVD ou les disques système ;
* ``utils.is_path_safe`` et ``config.FORBIDDEN_PATH_PARTS`` sur chaque chemin ;
* aucun lien/jonction réparse point n'est suivi ;
* whitelist utilisateur stricte (extensions et noms de dossiers) ;
* aucune suppression ici : la corbeille passe exclusivement par
  ``storage.send_to_recycle_bin`` depuis l'interface, après confirmation.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import psutil

from . import config, utils
from .utils import log

DRIVE_REMOVABLE = 2
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
WHITELIST_FILE = config.APP_DATA / "usb_whitelist.json"

# Liste volontairement étroite : l'utilisateur peut l'élargir, jamais le code.
DEFAULT_EXTENSIONS = (".tmp", ".temp", ".log", ".old", ".bak", ".dmp", ".cache", ".etl")
DEFAULT_FOLDERS = ("temp", "tmp", "cache", "logs")
_EXTENSION_RE = re.compile(r"^\.[a-z0-9_-]{1,15}$")
_FOLDER_RE = re.compile(r"^[a-z0-9_-]{1,40}$")


def _valid_extension(value) -> str:
    text = str(value or "").strip().lower()
    return text if _EXTENSION_RE.fullmatch(text) else ""


def _valid_folder(value) -> str:
    text = str(value or "").strip().lower().replace("\\", "/")
    return text if _FOLDER_RE.fullmatch(text) else ""


def load_whitelist() -> dict:
    """Retourne la whitelist utilisateur validée (jamais de joker '*')."""
    result = {
        "extensions": list(DEFAULT_EXTENSIONS),
        "folders": list(DEFAULT_FOLDERS),
    }
    try:
        if WHITELIST_FILE.exists():
            data = json.loads(WHITELIST_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                result["extensions"] = sorted(
                    {
                        item for item in map(_valid_extension, data.get("extensions", []))
                        if item
                    }
                ) or list(DEFAULT_EXTENSIONS)
                folders = {
                    item for item in map(_valid_folder, data.get("folders", [])) if item
                }
                result["folders"] = sorted(folders)  # vide = aucun dossier imposé
    except Exception as exc:
        log(f"Lecture whitelist USB : {exc}", "WARNING")
    return result


def save_whitelist(extensions, folders=None) -> dict:
    """Persiste la whitelist après validation stricte et retourne son contenu."""
    values = {
        "extensions": sorted(
            {item for item in map(_valid_extension, extensions or []) if item}
        ) or list(DEFAULT_EXTENSIONS),
        "folders": sorted({item for item in map(_valid_folder, folders or []) if item}),
    }
    try:
        config.ensure_app_dirs()
        WHITELIST_FILE.write_text(
            json.dumps(values, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception as exc:
        log(f"Écriture whitelist USB : {exc}", "WARNING")
    return values


def _logical_drives() -> list[str]:
    if sys.platform != "win32":
        return []
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        buffer = ctypes.create_unicode_buffer(1024)
        kernel32.GetLogicalDriveStringsW.argtypes = [ctypes.c_ulong]
        kernel32.GetLogicalDriveStringsW.restype = ctypes.c_ulong
        length = kernel32.GetLogicalDriveStringsW(len(buffer))
        if not length or length > len(buffer):
            return []
        raw = buffer.value.split("\x00")
        return [item for item in raw if item]
    except Exception as exc:
        log(f"Énumération des lecteurs : {exc}", "WARNING")
        return []


def is_removable_mount(mount: str | Path) -> bool:
    """Vrai uniquement pour un point de montage Windows amovible et sûr."""
    if sys.platform != "win32":
        return False
    text = str(mount).rstrip("\\") + "\\"
    if not utils.is_path_safe(text):
        return False
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
        kernel32.GetDriveTypeW.restype = ctypes.c_uint
        return kernel32.GetDriveTypeW(text) == DRIVE_REMOVABLE
    except Exception as exc:
        log(f"Type de lecteur impossible à lire : {exc}", "WARNING")
        return False


def removable_mounts() -> list[str]:
    """Points de montage amovibles réels, sans interroger l'espace disque."""
    return [device for device in _logical_drives() if is_removable_mount(device)]


def removable_drives() -> list[dict]:
    """Lecteurs amovibles réels, avec tailles réelles (psutil)."""
    drives: list[dict] = []
    for device in removable_mounts():
        try:
            usage = psutil.disk_usage(device)
        except OSError:
            # Lecteur amovible sans média : on l'affiche sans chiffre inventé.
            drives.append(
                {"device": device, "mount": device, "total": 0, "free": 0, "available": False}
            )
            continue
        drives.append(
            {
                "device": device,
                "mount": device,
                "total": int(usage.total),
                "free": int(usage.free),
                "available": True,
            }
        )
    return drives


def _is_reparse(path: Path) -> bool:
    """Refuse jonctions et liens symboliques (jamais de sortie du périmètre)."""
    try:
        if path.is_symlink():
            return True
    except OSError:
        return True
    if sys.platform == "win32":
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetFileAttributesW.argtypes = [ctypes.c_wchar_p]
            kernel32.GetFileAttributesW.restype = ctypes.c_ulong
            attributes = kernel32.GetFileAttributesW(str(path))
            return attributes != 0xFFFFFFFF and bool(attributes & FILE_ATTRIBUTE_REPARSE_POINT)
        except Exception:
            return True
    return False


@dataclass
class UsbSnapshot:
    mount: str = ""
    scanning: bool = False
    cancelled: bool = False
    scanned_files: int = 0
    scanned_bytes: int = 0
    candidates: list[dict] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""
    error: str = ""

    def summary(self) -> tuple[int, int]:
        """Résumé EXACT (fichiers, octets) des éléments actuellement listés."""
        return len(self.candidates), sum(int(item["size"]) for item in self.candidates)


class UsbScanner:
    """Scan en lecture seule, annulable, avec publications progressives."""

    def __init__(self) -> None:
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._snapshot = UsbSnapshot()

    def snapshot(self) -> UsbSnapshot:
        with self._lock:
            return self._snapshot

    def busy(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start_scan(
        self,
        root: str | Path,
        extensions=None,
        folders=None,
        require_removable: bool = True,
    ) -> tuple[bool, str]:
        if self.busy():
            return False, "Un scan USB est déjà en cours."
        mount = Path(root)
        if not mount.exists() or not mount.is_dir():
            return False, "Lecteur ou dossier introuvable."
        if not utils.is_path_safe(mount):
            return False, "Emplacement système refusé pour sécurité."
        if require_removable and not is_removable_mount(mount):
            return False, "Seuls les lecteurs amovibles peuvent être scannés."

        whitelist = load_whitelist()
        allowed_ext = sorted(
            {item for item in map(_valid_extension, extensions or whitelist["extensions"]) if item}
        )
        allowed_folders = sorted(
            {item for item in map(_valid_folder, folders or whitelist["folders"]) if item}
        )
        if not allowed_ext and not allowed_folders:
            return False, "Whitelist vide : aucun fichier ne peut être candidat."

        self._cancel.clear()
        with self._lock:
            self._snapshot = UsbSnapshot(
                mount=str(mount), scanning=True,
                started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
        self._thread = threading.Thread(
            target=self._worker,
            args=(mount, allowed_ext, allowed_folders),
            daemon=True,
            name="TGC-USB",
        )
        self._thread.start()
        return True, "Scan USB démarré (lecture seule)."

    def cancel(self) -> None:
        self._cancel.set()
        with self._lock:
            self._snapshot.scanning = False
            self._snapshot.cancelled = True

    def drop(self, paths) -> None:
        """Retire de la liste les éléments envoyés à la corbeille."""
        removed = {str(item) for item in paths}
        with self._lock:
            self._snapshot.candidates = [
                item for item in self._snapshot.candidates if item["path"] not in removed
            ]

    def _worker(self, root: Path, extensions: list[str], folders: list[str]) -> None:
        candidates: list[dict] = []
        scanned = total_bytes = 0
        last_update = time.time()
        try:
            for current, directories, files in os.walk(root, followlinks=False, onerror=lambda _e: None):
                if self._cancel.is_set():
                    break
                current_path = Path(current)
                if _is_reparse(current_path) or not utils.is_path_safe(current_path):
                    directories[:] = []
                    continue
                directories[:] = [
                    name for name in directories
                    if utils.is_path_safe(current_path / name)
                    and not _is_reparse(current_path / name)
                    and (not folders or name.lower() in folders)
                ]
                for filename in files:
                    if self._cancel.is_set():
                        break
                    full = current_path / filename
                    if not utils.is_path_safe(full) or _is_reparse(full):
                        continue
                    if extensions and Path(filename).suffix.lower() not in extensions:
                        continue
                    try:
                        info = full.stat()
                    except OSError:
                        continue
                    scanned += 1
                    total_bytes += int(info.st_size)
                    candidates.append(
                        {
                            "path": str(full),
                            "name": filename,
                            "size": int(info.st_size),
                            "modified": datetime.fromtimestamp(info.st_mtime).strftime("%Y-%m-%d"),
                        }
                    )
                if time.time() - last_update > 0.3:
                    with self._lock:
                        self._snapshot.candidates = list(candidates)
                        self._snapshot.scanned_files = scanned
                        self._snapshot.scanned_bytes = total_bytes
                    last_update = time.time()
        except Exception as exc:
            log(f"Scan USB : {exc}", "WARNING")
            with self._lock:
                self._snapshot.error = str(exc)

        with self._lock:
            self._snapshot.candidates = candidates
            self._snapshot.scanned_files = scanned
            self._snapshot.scanned_bytes = total_bytes
            self._snapshot.scanning = False
            self._snapshot.finished_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log(
            f"Scan USB terminé : {scanned} fichiers, {utils.format_size(total_bytes)} "
            f"(lecture seule, {root})."
        )
