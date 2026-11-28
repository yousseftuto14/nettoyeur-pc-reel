"""Navigation lazy et sûre de l'arborescence locale (lecture seule).

Racines autorisées : profil utilisateur et lecteurs amovibles réels uniquement.
Chaque chemin passe par ``config.FORBIDDEN_PATH_PARTS`` via ``utils.is_path_safe``
et par la même garde-fou que le comparateur. Les liens/jonctions ne sont jamais
suivis. Les tailles de dossiers ne sont calculées qu'à la demande, avec une
limite stricte de fichiers et une annulation possible.

Aucune fonction de ce module ne supprime : l'unique action de l'interface,
envoyer à la Corbeille, passe par ``storage.send_to_recycle_bin``.
"""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime
from pathlib import Path

from . import config, folder_compare, usb_scan, utils
from .utils import log

MAX_NAME = 120
_ROOTS_CACHE: dict = {"at": 0.0, "roots": []}


def _safe_directory(path: Path) -> bool:
    """Vérifie qu'un dossier est réel, non lié et hors liste noire."""
    try:
        if path.is_symlink() or not path.is_dir():
            return False
        return utils.is_path_safe(path)
    except OSError:
        return False


def safe_roots(refresh: bool = False) -> list[dict]:
    """Racines sûres réellement présentes : profil utilisateur + lecteurs USB.

    L'énumération matérielle n'a lieu qu'une fois par processus (``refresh=True``
    force une nouvelle lecture) : cette vue est reconstruite à chaque bascule
    de thème, et interroger Win32 à chaque fois est inutile et fragile avec un
    lecteur sans média. Brancher une clé USB demande donc de relancer l'app ou
    d'appeler explicitement ``refresh=True`` ; l'onglet STOCKAGE garde son
    bouton DÉTECTER USB dédié, lui aussi à la demande.
    """
    if not refresh and _ROOTS_CACHE["roots"]:
        return [dict(item) for item in _ROOTS_CACHE["roots"]]
    roots: list[dict] = []
    seen: set[str] = set()

    def add(path: Path, label: str) -> None:
        try:
            resolved = str(path.resolve())
        except OSError:
            return
        if resolved in seen or not _safe_directory(path):
            return
        if not folder_compare.is_allowed_root(path):
            return
        seen.add(resolved)
        roots.append(
            {
                "name": label,
                "path": str(path),
                "kind": "dir",
                "size": None,
                "modified": "",
                "detail": "racine sûre",
            }
        )

    home = Path.home()
    add(home, "PROFIL UTILISATEUR")
    for name in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"):
        add(home / name, name.upper())
    try:
        # Les racines n'ont pas besoin de l'espace disque : éviter
        # psutil.disk_usage() ici (appels répétés à chaque reconstruction).
        for mount in usb_scan.removable_mounts():
            if mount:
                add(Path(mount), f"USB {mount.rstrip(chr(92))}")
    except Exception as exc:
        log(f"Arborescence : lecteurs amovibles indisponibles ({exc}).", "WARNING")
    _ROOTS_CACHE["at"] = time.monotonic()
    _ROOTS_CACHE["roots"] = [dict(item) for item in roots]
    return roots


def is_safe_target(path: str | Path) -> tuple[bool, str]:
    """Vérifie qu'une cible peut être proposée pour la Corbeille."""
    target = Path(path)
    try:
        if target.is_symlink():
            return False, "Lien ou jonction refusé."
        if not target.exists():
            return False, "Élément introuvable."
        if not utils.is_path_safe(target):
            return False, "Chemin système protégé (System32, Windows, Defender…)."
        parent = target.parent if target.is_file() else target
        if not folder_compare.is_allowed_root(parent):
            return False, "Hors périmètre : profil utilisateur et lecteurs amovibles seulement."
    except OSError as exc:
        return False, f"Vérification impossible : {exc}"
    return True, ""


def list_children(path: str | Path, max_entries: int | None = None) -> dict:
    """Liste une seule profondeur, sans calculer les tailles de dossiers."""
    limit = max(1, int(max_entries if max_entries is not None else config.TREE_MAX_CHILDREN))
    folder = Path(path)
    result = {"path": str(folder), "rows": [], "truncated": False, "error": ""}
    allowed, reason = is_safe_target(folder)
    if not allowed or not folder.is_dir():
        result["error"] = reason or "Dossier non autorisé."
        return result
    rows: list[dict] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if len(rows) >= limit:
                    result["truncated"] = True
                    break
                try:
                    full = Path(entry.path)
                    if full.is_symlink() or not utils.is_path_safe(full):
                        continue
                    is_dir = entry.is_dir(follow_symlinks=False)
                    if not is_dir and not entry.is_file(follow_symlinks=False):
                        continue
                    info = entry.stat(follow_symlinks=False)
                    try:
                        modified = datetime.fromtimestamp(info.st_mtime).strftime("%Y-%m-%d %H:%M")
                    except (ValueError, OSError):
                        modified = ""
                    rows.append(
                        {
                            "name": entry.name[:MAX_NAME],
                            "path": str(full),
                            "kind": "dir" if is_dir else "file",
                            "size": int(info.st_size) if not is_dir else None,
                            "modified": modified,
                        }
                    )
                except OSError:
                    continue
    except OSError as exc:
        result["error"] = f"Lecture du dossier impossible : {exc}"
        return result
    rows.sort(key=lambda row: (row["kind"] != "dir", row["name"].casefold()))
    result["rows"] = rows
    return result


def folder_size(
    path: str | Path,
    cancel_event: threading.Event | None = None,
    progress=None,
    max_files: int | None = None,
) -> dict:
    """Taille réelle à la demande, bornée et annulable (jamais d'estimation)."""
    budget = max(1, int(max_files if max_files is not None else config.TREE_MAX_FILES))
    folder = Path(path)
    result = {"bytes": 0, "files": 0, "truncated": False, "cancelled": False}
    allowed, _reason = is_safe_target(folder)
    if not allowed or not folder.is_dir():
        return result

    def cancelled() -> bool:
        return cancel_event is not None and cancel_event.is_set()

    try:
        for current, directories, files in os.walk(
            folder, topdown=True, followlinks=False, onerror=lambda _exc: None
        ):
            if cancelled():
                result["cancelled"] = True
                break
            base = Path(current)
            directories[:] = [
                name for name in directories
                if not (base / name).is_symlink()
                and utils.is_path_safe(base / name)
            ]
            for name in files:
                if result["files"] >= budget or cancelled():
                    result["truncated"] = True
                    break
                full = base / name
                try:
                    if full.is_symlink() or not utils.is_path_safe(full):
                        continue
                    result["bytes"] += full.stat().st_size
                    result["files"] += 1
                    if progress and result["files"] % 100 == 0:
                        progress(result["files"], 0, "Mesure réelle en cours")
                except OSError:
                    continue
            if result["files"] >= budget:
                result["truncated"] = True
                break
    except OSError as exc:
        log(f"Arborescence : taille impossible ({exc}).", "WARNING")
    return result


def describe_target(path: str | Path) -> dict:
    """Résumé exact d'une cible avant envoi à la Corbeille."""
    target = Path(path)
    allowed, reason = is_safe_target(target)
    summary = {
        "path": str(target),
        "name": target.name[:MAX_NAME],
        "kind": "dossier" if target.is_dir() else "fichier",
        "bytes": 0,
        "files": 0,
        "truncated": False,
        "safe": allowed,
        "reason": reason,
    }
    if not allowed:
        return summary
    try:
        if target.is_file():
            summary["bytes"] = max(0, int(target.stat().st_size))
            summary["files"] = 1
        else:
            measured = folder_size(target)
            summary["bytes"] = measured["bytes"]
            summary["files"] = measured["files"]
            summary["truncated"] = measured["truncated"]
    except OSError as exc:
        summary["safe"] = False
        summary["reason"] = f"Lecture impossible : {exc}"
    return summary
