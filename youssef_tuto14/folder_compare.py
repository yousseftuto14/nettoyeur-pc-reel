"""Comparateur de dossiers local, récursif et strictement en lecture seule.

Les deux arborescences sont parcourues dans un thread annulable. Les hash
SHA-256 ne sont calculés **que** pour les fichiers présents des deux côtés
avec la même taille. Aucune fonction de ce module ne supprime, déplace ou
modifie un fichier : l'interface affiche quatre listes factuelles et n'offre
aucune suppression depuis ce comparateur.
"""

from __future__ import annotations

import hashlib
import os
import threading
from datetime import datetime
from pathlib import Path

from . import usb_scan, utils
from .utils import log

MAX_FILES_PER_SIDE = 5000
MAX_HASH_BYTES = 2 * 1024 * 1024 * 1024  # 2 Guo de hachage par comparaison
_CHUNK = 1024 * 1024
_SKIP_DIRS = frozenset(
    {".git", ".svn", "__pycache__", "node_modules", ".cache", "$Recycle.Bin"}
)


def is_allowed_root(path: str | Path) -> bool:
    """Racine autorisée : dossier utilisateur ou lecteur amovible uniquement."""
    try:
        source = Path(path)
        if source.is_symlink() or not source.is_dir():
            return False
        resolved = source.resolve()
    except OSError:
        return False
    if not utils.is_path_safe(resolved):
        return False
    try:
        home = Path.home().resolve()
    except OSError:
        home = None
    if home is not None:
        try:
            resolved.relative_to(home)
            return True
        except ValueError:
            pass
    try:
        return bool(usb_scan.is_removable_mount(resolved))
    except Exception:
        return False


def _cancelled(event: threading.Event | None) -> bool:
    return event is not None and event.is_set()


def _sha256(
    path: Path, event: threading.Event | None, budget: list[int]
) -> str | None:
    """Hash en flux, annulable, avec budget global de lecture."""
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if size > budget[0]:
        return None
    budget[0] -= size
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            while True:
                if _cancelled(event):
                    return None
                chunk = handle.read(_CHUNK)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest().lower()


def _walk(
    root: Path,
    event: threading.Event | None,
    progress,
    done: list[int],
    total: int,
) -> tuple[dict[str, dict], int]:
    """Indexe les fichiers par chemin relatif, sans jamais suivre de lien."""
    index: dict[str, dict] = {}
    skipped = 0
    for current, directories, files in os.walk(
        root, topdown=True, followlinks=False, onerror=lambda _exc: None
    ):
        if _cancelled(event) or len(index) >= MAX_FILES_PER_SIDE:
            break
        base = Path(current)
        directories[:] = [
            name for name in directories
            if name not in _SKIP_DIRS
            and not name.startswith(".")
            and not (base / name).is_symlink()
            and utils.is_path_safe(base / name)
        ]
        for name in files:
            if _cancelled(event) or len(index) >= MAX_FILES_PER_SIDE:
                break
            full = base / name
            if full.is_symlink() or not utils.is_path_safe(full):
                skipped += 1
                continue
            try:
                info = full.stat()
            except OSError:
                skipped += 1
                continue
            if not full.is_file():
                skipped += 1
                continue
            try:
                relative = full.relative_to(root).as_posix()
            except ValueError:
                skipped += 1
                continue
            index[relative] = {
                "path": str(full),
                "size": int(info.st_size),
                "modified": datetime.fromtimestamp(info.st_mtime).strftime("%Y-%m-%d %H:%M"),
            }
            done[0] += 1
            if progress and done[0] % 100 == 0:
                progress(done[0], total, "Parcours des dossiers")
    return index, skipped


def _row(relative: str, info: dict, detail: str = "") -> dict:
    return {
        "path": relative,
        "size": utils.format_size(info["size"]),
        "modified": info["modified"],
        "absolute": info["path"],
        "detail": detail,
    }


def compare_folders(
    left: str | Path,
    right: str | Path,
    cancel_event: threading.Event | None = None,
    progress=None,
) -> dict:
    """Compare deux dossiers autorisés et retourne quatre listes réelles.

    Retourne ``left_only``, ``right_only``, ``different``, ``identical``,
    ``skipped`` (limites) et ``errors``. Les hash ne sont calculés que pour
    les fichiers de même taille présents des deux côtés.
    """
    left_path, right_path = Path(left), Path(right)
    if not is_allowed_root(left_path) or not is_allowed_root(right_path):
        raise ValueError(
            "Dossiers refusés : seuls les dossiers utilisateur et les lecteurs "
            "amovibles sûrs sont autorisés."
        )

    done = [0]
    total = MAX_FILES_PER_SIDE * 2
    left_index, left_skipped = _walk(left_path, cancel_event, progress, done, total)
    right_index, right_skipped = _walk(right_path, cancel_event, progress, done, total)
    if progress:
        progress(done[0], total, "Comparaison des tailles")

    left_only = [
        _row(key, info) for key, info in sorted(left_index.items())
        if key not in right_index
    ]
    right_only = [
        _row(key, info) for key, info in sorted(right_index.items())
        if key not in left_index
    ]
    different: list[dict] = []
    identical: list[dict] = []
    skipped: list[dict] = []
    budget = [MAX_HASH_BYTES]

    for key in sorted(set(left_index) & set(right_index)):
        if _cancelled(cancel_event):
            break
        left_info, right_info = left_index[key], right_index[key]
        if left_info["size"] != right_info["size"]:
            different.append(
                _row(key, left_info, f"tailles : {left_info['size']} ≠ {right_info['size']} octets")
            )
            continue
        left_hash = _sha256(Path(left_info["path"]), cancel_event, budget)
        right_hash = _sha256(Path(right_info["path"]), cancel_event, budget)
        if left_hash is None or right_hash is None:
            skipped.append(
                _row(key, left_info, "même taille, hash non vérifié (annulation ou limite)")
            )
            continue
        if left_hash == right_hash:
            identical.append(_row(key, left_info, f"SHA-256 {left_hash[:16]}…"))
        else:
            different.append(
                _row(key, left_info, "même taille mais contenu différent (SHA-256)")
            )
        if progress:
            done[0] += 1
            if done[0] % 100 == 0:
                progress(done[0], total, "Vérification SHA-256")

    for skipped_count, origin in ((left_skipped, left_path), (right_skipped, right_path)):
        if skipped_count:
            skipped.append(
                {
                    "path": f"lecture ignorée ({origin})", "size": "", "modified": "",
                    "absolute": "", "detail": f"{skipped_count} élément(s)",
                }
            )
    result = {
        "left": str(left_path),
        "right": str(right_path),
        "left_only": left_only,
        "right_only": right_only,
        "different": different,
        "identical": identical,
        "skipped": skipped,
        "errors": [],
        "cancelled": _cancelled(cancel_event),
    }
    log(
        f"Comparaison dossiers {'annulée' if result['cancelled'] else 'terminée'} : "
        f"{len(left_only)} gauche, {len(right_only)} droite, "
        f"{len(different)} différents, {len(identical)} identiques."
    )
    return result
