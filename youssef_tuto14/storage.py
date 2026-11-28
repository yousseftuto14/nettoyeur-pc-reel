"""Analyse du stockage en arrière-plan : disques, I/O et gros fichiers."""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import psutil

from . import utils
from .config import STORAGE_MIN_FILE_MB
from .utils import log


@dataclass
class StorageSnapshot:
    drives: list[dict] = field(default_factory=list)
    read_bps: float = 0.0
    write_bps: float = 0.0
    large_files: list[dict] = field(default_factory=list)
    folders: list[dict] = field(default_factory=list)
    scanned_files: int = 0
    scanned_bytes: int = 0
    root: str = "—"
    scanning: bool = False
    started_at: str = ""


class StorageScanner:
    """Scan non bloquant, annulable, avec mises à jour progressives."""

    def __init__(self) -> None:
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._snapshot = StorageSnapshot()
        self._last_io = psutil.disk_io_counters()
        self._last_io_time = time.time()
        self.refresh_drives()
        self.sample_io()

    # ------------------------------------------------------------------
    def snapshot(self) -> StorageSnapshot:
        with self._lock:
            return self._snapshot

    def refresh_drives(self) -> None:
        drives: list[dict] = []
        for partition in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(partition.mountpoint)
                drives.append(
                    {
                        "device": partition.device,
                        "mount": partition.mountpoint,
                        "total": usage.total,
                        "used": usage.used,
                        "free": usage.free,
                        "percent": usage.percent,
                        "fstype": partition.fstype,
                    }
                )
            except OSError:
                continue
        with self._lock:
            self._snapshot.drives = drives

    def sample_io(self) -> None:
        current = psutil.disk_io_counters()
        now = time.time()
        elapsed = max(0.01, now - self._last_io_time)
        if current and self._last_io:
            read = max(0, current.read_bytes - self._last_io.read_bytes) / elapsed
            write = max(0, current.write_bytes - self._last_io.write_bytes) / elapsed
        else:
            read = write = 0.0
        self._last_io = current
        self._last_io_time = now
        with self._lock:
            self._snapshot.read_bps = float(read)
            self._snapshot.write_bps = float(write)

    # ------------------------------------------------------------------
    def start_scan(
        self, root: str | Path, min_size_mb: float = STORAGE_MIN_FILE_MB
    ) -> tuple[bool, str]:
        if self._thread and self._thread.is_alive():
            return False, "Un scan est déjà en cours."
        root_path = Path(root)
        if not root_path.exists() or not root_path.is_dir():
            return False, "Dossier introuvable."
        if not utils.is_path_safe(root_path):
            return False, "Emplacement système refusé pour sécurité."

        self._cancel.clear()
        with self._lock:
            self._snapshot = StorageSnapshot(
                root=str(root_path), scanning=True,
                started_at=datetime.now().strftime("%H:%M:%S"),
            )
        self._thread = threading.Thread(
            target=self._scan_worker,
            args=(root_path, min_size_mb),
            daemon=True,
            name="TGC-Storage",
        )
        self._thread.start()
        return True, "Scan démarré."

    def cancel(self) -> None:
        self._cancel.set()
        with self._lock:
            self._snapshot.scanning = False

    def _scan_worker(self, root: Path, min_size_mb: float) -> None:
        threshold = int(min_size_mb * 1024 * 1024)
        large_files: list[dict] = []
        folder_sizes: dict[str, int] = defaultdict(int)
        folder_counts: dict[str, int] = defaultdict(int)
        scanned = 0
        total_bytes = 0
        last_update = time.time()

        try:
            for current, directories, files in os.walk(root, onerror=lambda _e: None):
                if self._cancel.is_set():
                    break
                # Jamais de liens/jonctions ni de chemin interdit : le scan
                # reste dans la racine choisie par l'utilisateur.
                directories[:] = [
                    name for name in directories
                    if not (Path(current) / name).is_symlink()
                    and utils.is_path_safe(Path(current) / name)
                ]
                for filename in files:
                    if (Path(current) / filename).is_symlink():
                        continue
                    if self._cancel.is_set():
                        break
                    full = Path(current) / filename
                    try:
                        info = full.stat()
                    except OSError:
                        continue
                    scanned += 1
                    total_bytes += info.st_size
                    relative = Path(current).relative_to(root)
                    top = str(relative.parts[0]) if relative.parts else "(racine)"
                    folder_sizes[top] += info.st_size
                    folder_counts[top] += 1
                    if info.st_size >= threshold:
                        large_files.append(
                            {
                                "path": str(full),
                                "name": filename,
                                "size": int(info.st_size),
                                "modified": datetime.fromtimestamp(info.st_mtime).strftime("%Y-%m-%d"),
                            }
                        )

                if time.time() - last_update > 0.35:
                    large_files.sort(key=lambda item: item["size"], reverse=True)
                    folders = [
                        {
                            "name": name,
                            "size": size,
                            "files": folder_counts[name],
                        }
                        for name, size in sorted(
                            folder_sizes.items(), key=lambda item: item[1], reverse=True
                        )[:40]
                    ]
                    with self._lock:
                        self._snapshot.large_files = list(large_files[:150])
                        self._snapshot.folders = folders
                        self._snapshot.scanned_files = scanned
                        self._snapshot.scanned_bytes = total_bytes
                    last_update = time.time()
        except Exception as exc:
            log(f"Scan stockage : {exc}", "WARNING")

        large_files.sort(key=lambda item: item["size"], reverse=True)
        folders = [
            {"name": name, "size": size, "files": folder_counts[name]}
            for name, size in sorted(
                folder_sizes.items(), key=lambda item: item[1], reverse=True
            )[:40]
        ]
        with self._lock:
            self._snapshot.large_files = large_files[:150]
            self._snapshot.folders = folders
            self._snapshot.scanned_files = scanned
            self._snapshot.scanned_bytes = total_bytes
            self._snapshot.scanning = False
        log(f"Scan stockage terminé : {scanned} fichiers, {utils.format_size(total_bytes)}")


def send_to_recycle_bin(path: str | Path) -> tuple[bool, str]:
    """Envoie un fichier/dossier à la corbeille (réversible, jamais suppression directe)."""
    target = Path(path)
    if not target.exists():
        return False, "Élément introuvable."
    if target.is_symlink() or not utils.is_path_safe(target):
        return False, "Emplacement système protégé — suppression refusée."

    # Échappement PowerShell des guillemets simples : un nom de fichier
    # contenant une apostrophe ne peut pas casser (ni détourner) la commande.
    literal = str(target).replace("'", "''")
    if target.is_dir():
        command = (
            "Add-Type -AssemblyName Microsoft.VisualBasic; "
            "[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory("
            f"'{literal}', 'OnlyErrorDialogs', 'SendToRecycleBin')"
        )
    else:
        command = (
            "Add-Type -AssemblyName Microsoft.VisualBasic; "
            "[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile("
            f"'{literal}', 'OnlyErrorDialogs', 'SendToRecycleBin')"
        )
    ok, output = utils.run_command(["powershell", "-NoProfile", "-Command", command], timeout=25)
    if ok:
        log(f"Corbeille : {target}")
        return True, "Envoyé à la corbeille."
    return False, output or "Échec de l'opération."
