"""Recherche de doublons dans les dossiers publics de l'utilisateur.

Deux phases : regroupement par taille, puis empreinte SHA-256 uniquement sur
les candidats. Aucun fichier n'est modifié ni supprimé ici : la suppression
reste à la charge de l'interface, exclusivement via la Corbeille Windows.
"""

from __future__ import annotations

import hashlib
import os
import threading
from collections import defaultdict
from pathlib import Path

from . import utils
from .utils import log

# Bornes de taille : on ignore les fichiers insignifiants et les très gros
# fichiers dont le hashage coûterait trop de ressources.
MIN_FILE_SIZE = 4 * 1024                 # 4 Ko
MAX_FILE_SIZE = 512 * 1024 * 1024        # 512 Mo
PUBLIC_FOLDER_NAMES = (
    "Downloads", "Documents", "Desktop", "Pictures", "Movies", "Music",
)

_CHUNK_SIZE = 1024 * 1024
_SKIP_DIR_NAMES = frozenset({".git", ".svn", "__pycache__", "node_modules", ".cache"})


def _inside(path: Path, parent: Path) -> bool:
    """True si path est contenu dans parent (comparaison de chemins résolus)."""
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def public_roots() -> list[Path]:
    """Racines publiques autorisées, résolues et vérifiées (jamais System32)."""
    try:
        home = Path.home().resolve()
    except OSError:
        return []
    roots: list[Path] = []
    seen: set[Path] = set()
    for base in (home, home / "OneDrive"):
        try:
            resolved_base = base.resolve()
        except OSError:
            continue
        if resolved_base != home and not _inside(resolved_base, home):
            continue
        for name in PUBLIC_FOLDER_NAMES:
            candidate = base / name
            try:
                if not candidate.is_dir() or candidate.is_symlink():
                    continue
                resolved = candidate.resolve()
            except OSError:
                continue
            if resolved == home or not _inside(resolved, home):
                continue
            if not utils.is_path_safe(resolved) or resolved in seen:
                continue
            seen.add(resolved)
            roots.append(resolved)
    return roots


def is_public_path(path: str | Path) -> bool:
    """Garde-fou avant toute action : le chemin doit être dans une racine publique."""
    try:
        resolved = Path(path).resolve()
    except OSError:
        return False
    if not resolved.is_file() or not utils.is_path_safe(resolved):
        return False
    return any(_inside(resolved, root) for root in public_roots())


def _cancelled(cancel_event: threading.Event | None) -> bool:
    return cancel_event is not None and cancel_event.is_set()


def _sha256(path: Path, cancel_event: threading.Event | None) -> str | None:
    """Empreinte SHA-256 en flux, avec contrôle d'annulation."""
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            while True:
                if _cancelled(cancel_event):
                    return None
                chunk = handle.read(_CHUNK_SIZE)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest().lower()


def hash_file(path: str | Path, cancel_event: threading.Event | None = None) -> str | None:
    """Empreinte publique : utilisée pour revérifier avant la corbeille."""
    try:
        resolved = Path(path).resolve()
    except OSError:
        return None
    if not resolved.is_file() or not utils.is_path_safe(resolved):
        return None
    return _sha256(resolved, cancel_event)


def scan_duplicates(
    max_groups: int = 40, cancel_event: threading.Event | None = None
) -> list[dict]:
    """Trouve les doublons par taille puis SHA-256.

    Retourne une liste de groupes ``{"hash", "size", "count", "paths"}``
    triés par espace récupérable décroissant, limitée à ``max_groups``.
    ``cancel_event`` permet d'interrompre proprement un scan lancé dans un
    thread ; les groupes déjà calculés sont alors retournés.
    """
    limit = max(1, int(max_groups))
    roots = public_roots()
    if not roots:
        log("Scan doublons : aucun dossier public sûr disponible.")
        return []

    by_size: dict[int, list[Path]] = defaultdict(list)
    scanned = 0
    total_bytes = 0

    for root in roots:
        if _cancelled(cancel_event):
            break
        for current, directories, files in os.walk(
            root, topdown=True, followlinks=False, onerror=lambda _exc: None
        ):
            if _cancelled(cancel_event):
                break
            current_path = Path(current)
            # On élague les liens/jonctions et les dossiers techniques : jamais
            # de sortie des racines publiques, même via un raccourci.
            directories[:] = [
                name for name in directories
                if name not in _SKIP_DIR_NAMES
                and not name.startswith(".")
                and not (current_path / name).is_symlink()
                and utils.is_path_safe(current_path / name)
            ]
            for name in files:
                if _cancelled(cancel_event):
                    break
                if name.startswith("."):
                    continue
                full = current_path / name
                if full.is_symlink() or not utils.is_path_safe(full):
                    continue
                try:
                    size = full.stat().st_size
                except OSError:
                    continue
                if size < MIN_FILE_SIZE or size > MAX_FILE_SIZE:
                    continue
                scanned += 1
                total_bytes += size
                by_size[size].append(full)

    hashed: dict[tuple[int, str], list[str]] = defaultdict(list)
    if not _cancelled(cancel_event):
        for size, candidates in by_size.items():
            if len(candidates) < 2:
                continue
            if _cancelled(cancel_event):
                break
            for path in candidates:
                if _cancelled(cancel_event):
                    break
                digest = _sha256(path, cancel_event)
                if digest:
                    hashed[(size, digest)].append(str(path))

    groups = [
        {"hash": digest, "size": size, "count": len(paths), "paths": paths}
        for (size, digest), paths in hashed.items()
        if len(paths) > 1
    ]
    groups.sort(
        key=lambda group: (group["size"] * (group["count"] - 1), group["size"]),
        reverse=True,
    )
    state = "annulé" if _cancelled(cancel_event) else "terminé"
    log(
        f"Scan doublons {state} : {scanned} fichiers, "
        f"{utils.format_size(total_bytes)} analysés, {len(groups)} groupes."
    )
    return groups[:limit]
