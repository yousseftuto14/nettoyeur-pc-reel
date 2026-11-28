"""Recherche de doublons dans les dossiers publics de l'utilisateur.

Deux phases : regroupement par taille, puis empreinte SHA-256 uniquement sur
les candidats. Aucun fichier n'est modifié ni supprimé ici : la suppression
reste à la charge de l'interface, exclusivement via la Corbeille Windows.
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from . import utils
from .utils import log

# Bornes de taille : on ignore les fichiers insignifiants et les très gros
# fichiers dont le hashage coûterait trop de ressources.
MIN_FILE_SIZE = 4 * 1024                 # 4 Ko
MAX_FILE_SIZE = 512 * 1024 * 1024        # 512 Mo
DEFAULT_FUZZY_SCORE = 0.86               # seuil de similarité de nom
MAX_FUZZY_FILES = 4000                   # borne haute du comparaison par paires
MAX_HASH_FILES = 20000                   # garde-fou : nombre max de fichiers à hacher
MAX_SCAN_SECONDS = 90                    # garde-fou : durée max d'un scan (secondes)
MAX_FUZZY_COMPARISONS = 300000           # garde-fou : nombre max de comparaisons de noms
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
    max_groups: int = 40,
    cancel_event: threading.Event | None = None,
    progress=None,
) -> list[dict]:
    """Trouve les doublons par taille puis SHA-256.

    Retourne une liste de groupes ``{"hash", "size", "count", "paths"}``
    triés par espace récupérable décroissant, limitée à ``max_groups``.
    ``cancel_event`` permet d'interrompre proprement un scan lancé dans un
    thread ; les groupes déjà calculés sont alors retournés. ``progress``
    reçoit ``(done, total, message)`` pour afficher une progression réelle.

    Garde-fous anti-blocage : nombre de fichiers hachés, durée maximale et
    annulation vérifiés à chaque étape. Un scan tronqué est honnêtement
    signalé dans le log et laisse les groupes déjà trouvés utilisables.
    """
    limit = max(1, int(max_groups))
    deadline = time.monotonic() + MAX_SCAN_SECONDS
    roots = public_roots()
    if not roots:
        log("Scan doublons : aucun dossier public sûr disponible.")
        return []

    def _stop() -> bool:
        return _cancelled(cancel_event) or time.monotonic() >= deadline

    by_size: dict[int, list[Path]] = defaultdict(list)
    scanned = 0
    total_bytes = 0

    for root in roots:
        if _stop():
            break
        for current, directories, files in os.walk(
            root, topdown=True, followlinks=False, onerror=lambda _exc: None
        ):
            if _stop():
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
                if _stop() or scanned >= MAX_HASH_FILES:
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
                if progress and scanned % 100 == 0:
                    progress(scanned, MAX_HASH_FILES, "Collecte des fichiers publics")

    hashed: dict[tuple[int, str], list[str]] = defaultdict(list)
    candidates_total = sum(len(items) for items in by_size.values() if len(items) > 1)
    hashed_count = 0
    if not _stop():
        for size, candidates in by_size.items():
            if len(candidates) < 2:
                continue
            if _stop() or hashed_count >= MAX_HASH_FILES:
                break
            for path in candidates:
                if _stop() or hashed_count >= MAX_HASH_FILES:
                    break
                digest = _sha256(path, cancel_event)
                hashed_count += 1
                if digest:
                    hashed[(size, digest)].append(str(path))
                if progress and hashed_count % 25 == 0:
                    progress(hashed_count, candidates_total or 1, "Calcul des empreintes SHA-256")

    groups = [
        {"mode": "hash", "hash": digest, "size": size,
         "count": len(paths), "paths": paths,
         "sizes": {path: size for path in paths}}
        for (size, digest), paths in hashed.items()
        if len(paths) > 1
    ]
    groups.sort(
        key=lambda group: (group["size"] * (group["count"] - 1), group["size"]),
        reverse=True,
    )
    if _cancelled(cancel_event):
        state = "annulé"
    elif time.monotonic() >= deadline or scanned >= MAX_HASH_FILES:
        state = f"tronqué (garde-fou {MAX_HASH_FILES} fichiers / {MAX_SCAN_SECONDS}s)"
    else:
        state = "terminé"
    log(
        f"Scan doublons {state} : {scanned} fichiers, "
        f"{utils.format_size(total_bytes)} analysés, {len(groups)} groupes."
    )
    if progress:
        progress(hashed_count or scanned, candidates_total or scanned or 1, f"Scan {state}")
    return groups[:limit]


# ---------------------------------------------------------------------------
# 5.4.0 — doublons flous par similarité de NOM (jamais à la place du hash)
# ---------------------------------------------------------------------------
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_name(name: str) -> str:
    """Nom normalisé : minuscules, sans accents, espaces ni ponctuation."""
    text = unicodedata.normalize("NFKD", str(name or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return _NON_ALNUM.sub("", text.casefold())


def name_similarity(first: str, second: str) -> float:
    """Similarité 0..1 entre deux noms (difflib.SequenceMatcher)."""
    left, right = normalize_name(first), normalize_name(second)
    if not left or not right:
        return 0.0
    return float(SequenceMatcher(None, left, right).ratio())


def _fuzzy_files(root: Path, cancel_event, progress) -> list[dict]:
    """Collecte des fichiers publics sûrs, avec progression et annulation."""
    found: list[dict] = []
    for current, directories, files in os.walk(
        root, topdown=True, followlinks=False, onerror=lambda _exc: None
    ):
        if _cancelled(cancel_event) or len(found) >= MAX_FUZZY_FILES:
            break
        base = Path(current)
        directories[:] = [
            name for name in directories
            if name not in _SKIP_DIR_NAMES
            and not name.startswith(".")
            and not (base / name).is_symlink()
            and utils.is_path_safe(base / name)
        ]
        for name in files:
            if _cancelled(cancel_event) or len(found) >= MAX_FUZZY_FILES:
                break
            if name.startswith("."):
                continue
            full = base / name
            if full.is_symlink() or not utils.is_path_safe(full):
                continue
            try:
                size = full.stat().st_size
            except OSError:
                continue
            if size < MIN_FILE_SIZE or size > MAX_FILE_SIZE:
                continue
            found.append(
                {
                    "path": str(full),
                    "name": name,
                    "normalized": normalize_name(name),
                    "size": int(size),
                }
            )
            if progress and len(found) % 100 == 0:
                progress(len(found), MAX_FUZZY_FILES, "Collecte des fichiers publics")
    return found


def scan_fuzzy_duplicates(
    min_score: float = DEFAULT_FUZZY_SCORE,
    max_groups: int = 40,
    cancel_event: threading.Event | None = None,
    progress=None,
) -> list[dict]:
    """Groupes de fichiers dont le NOM est proche (lecture seule, annulable).

    ``progress(done, total, message)`` est appelé depuis le thread de scan ;
    l'interface doit le répercuter via ``after``. Aucun fichier n'est modifié.
    """
    try:
        threshold = max(0.50, min(0.99, float(min_score)))
    except (TypeError, ValueError):
        threshold = DEFAULT_FUZZY_SCORE
    limit = max(1, int(max_groups))
    deadline = time.monotonic() + MAX_SCAN_SECONDS

    def _stop() -> bool:
        return _cancelled(cancel_event) or time.monotonic() >= deadline

    files: list[dict] = []
    for root in public_roots():
        if _stop():
            break
        files.extend(_fuzzy_files(root, cancel_event, progress))
        if _stop():
            break
    files.sort(key=lambda item: item["path"])
    files = files[:MAX_FUZZY_FILES]
    if len(files) < 2:
        log("Scan doublons flous terminé : moins de deux fichiers candidats.")
        return []

    # Union-find : chaque paire suffisamment proche fusionne ses groupes.
    parent = list(range(len(files)))
    edges: list[tuple[int, int, float]] = []

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    by_extension: dict[str, list[int]] = defaultdict(list)
    for index, item in enumerate(files):
        by_extension[Path(item["name"]).suffix.lower()].append(index)

    compared = 0
    total = sum(len(group) * (len(group) - 1) // 2 for group in by_extension.values())
    truncated = False
    for indices in by_extension.values():
        for offset, left_index in enumerate(indices):
            if _stop() or compared >= MAX_FUZZY_COMPARISONS:
                truncated = True
                break
            left = files[left_index]
            normalized_left = left["normalized"]
            for right_index in indices[offset + 1:]:
                if _stop() or compared >= MAX_FUZZY_COMPARISONS:
                    truncated = True
                    break
                right = files[right_index]
                normalized_right = right["normalized"]
                # Garde de coût : une similarité > 0.86 implique des longueurs
                # proches ; on évite les comparaisons inutiles.
                if abs(len(normalized_left) - len(normalized_right)) > max(2, len(normalized_left) // 5):
                    continue
                score = SequenceMatcher(None, normalized_left, normalized_right).ratio()
                compared += 1
                if score >= threshold:
                    edges.append((left_index, right_index, score))
                    first_root, second_root = find(left_index), find(right_index)
                    if first_root != second_root:
                        parent[second_root] = first_root
            if progress and compared % 500 == 0:
                progress(min(compared, total) or compared, total or 1, "Comparaison des noms")
        if truncated:
            break

    clusters: dict[int, list[int]] = defaultdict(list)
    for index in range(len(files)):
        clusters[find(index)].append(index)

    groups: list[dict] = []
    for members in clusters.values():
        if len(members) < 2:
            continue
        paths = sorted(files[index]["path"] for index in members)
        sizes = {files[index]["path"]: files[index]["size"] for index in members}
        scores = [
            score for left, right, score in edges
            if find(left) == find(members[0]) and find(right) == find(members[0])
        ]
        # Score conservatif : le plus faible lien du groupe, jamais une valeur
        # inventée. Les groupes non connectés directement gardent le seuil.
        score = round(min(scores), 4) if scores else round(threshold, 4)
        group_size = max(sizes.values())
        groups.append(
            {
                "mode": "fuzzy",
                "score": score,
                "hash": "",
                "size": group_size,
                "count": len(paths),
                "paths": paths,
                "sizes": sizes,
            }
        )
        if len(groups) >= limit:
            break

    groups.sort(
        key=lambda group: (group["score"], group["size"] * (group["count"] - 1)),
        reverse=True,
    )
    if _cancelled(cancel_event):
        state = "annulé"
    elif truncated:
        state = f"tronqué (garde-fou {MAX_FUZZY_COMPARISONS} comparaisons / {MAX_SCAN_SECONDS}s)"
    else:
        state = "terminé"
    log(
        f"Scan doublons flous {state} : {len(files)} fichiers, "
        f"{compared} paires comparées, seuil {threshold:.2f}, {len(groups)} groupes."
    )
    if progress:
        progress(compared, total or compared or 1, f"Scan flou {state}")
    return groups[:limit]
