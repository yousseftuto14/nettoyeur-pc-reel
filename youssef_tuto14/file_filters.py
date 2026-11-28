"""Filtres réels appliqués aux résultats déjà calculés par les scans.

Aucune valeur n'est estimée : les tailles et les dates viennent des
``StorageSnapshot`` / groupes de doublons existants (ou du système de fichiers
quand l'âge d'un doublon est demandé). Ces filtres ne lancent aucun scan et ne
modifient aucun fichier : la suppression reste à la charge de l'interface,
exclusivement via la Corbeille Windows.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

MB = 1024 * 1024


def parse_extensions(raw) -> tuple[str, ...]:
    """Liste d'extensions normalisées depuis une saisie « .tmp, .log, jpg »."""
    if not isinstance(raw, str):
        return ()
    result: list[str] = []
    for piece in raw.replace(";", ",").replace(" ", ",").split(","):
        value = piece.strip().lower()
        if not value:
            continue
        if not value.startswith("."):
            value = "." + value
        if not value[1:].isalnum():
            raise ValueError(f"Extension invalide : {piece!r}.")
        if value not in result:
            result.append(value)
    return tuple(result)


def _age_ok(modified, max_age_days: int | None, now: date) -> bool:
    """Vrai si la date indiquée n'est pas plus ancienne que la limite."""
    if max_age_days is None:
        return True
    raw = str(modified or "").strip()
    parsed: date | None = None
    for fmt, length in (
        ("%Y-%m-%d", 10),
        ("%Y-%m-%d %H:%M:%S", 19),
        ("%Y-%m-%dT%H:%M:%S", 19),
    ):
        try:
            parsed = datetime.strptime(raw[:length], fmt).date()
            break
        except (ValueError, TypeError):
            continue
    return parsed is not None and 0 <= (now - parsed).days <= max_age_days


@dataclass(frozen=True)
class FileFilters:
    """Ensemble de filtres passifs ; ``include`` vide signifie « toutes »."""

    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    min_bytes: int = 0
    max_age_days: int | None = None

    def matches(
        self, path, size: int | None = None, modified=None, now: date | None = None
    ) -> bool:
        """Teste un fichier sans jamais le modifier ni estimer ses valeurs."""
        name = str(getattr(path, "name", path) or "").lower()
        suffix = Path(str(name)).suffix.lower()
        if self.include and suffix not in self.include:
            return False
        if self.exclude and suffix in self.exclude:
            return False
        try:
            value = int(size) if size is not None else int(Path(path).stat().st_size)
        except (OSError, TypeError, ValueError):
            return False
        if value < self.min_bytes:
            return False
        return _age_ok(modified, self.max_age_days, now or date.today())

    def describe(self) -> str:
        parts = []
        if self.include:
            parts.append("inclure " + ", ".join(self.include))
        if self.exclude:
            parts.append("exclure " + ", ".join(self.exclude))
        if self.min_bytes:
            parts.append(f"≥ {self.min_bytes / MB:g} Mo")
        if self.max_age_days is not None:
            parts.append(f"≤ {self.max_age_days} jours")
        return " · ".join(parts) or "aucun filtre"


def parse_filters(
    include_text="",
    exclude_text="",
    min_mb_text="",
    max_age_text="",
) -> FileFilters:
    """Construit des filtres depuis l'UI ; lève ``ValueError`` si saisie invalide."""
    include = parse_extensions(include_text)
    exclude = parse_extensions(exclude_text)
    try:
        minimum = float(str(min_mb_text or "0").strip() or "0")
    except ValueError as exc:
        raise ValueError("Taille minimale invalide (nombre de Mo attendu).") from exc
    if minimum < 0 or minimum > 100000:
        raise ValueError("Taille minimale hors limites (0 – 100000 Mo).")
    raw_age = str(max_age_text or "").strip()
    if not raw_age:
        max_age = None
    else:
        try:
            max_age = int(float(raw_age))
        except ValueError as exc:
            raise ValueError("Ancienneté maximale invalide (nombre de jours attendu).") from exc
        if max_age < 0 or max_age > 36500:
            raise ValueError("Ancienneté maximale hors limites (0 – 36500 jours).")
    return FileFilters(include, exclude, int(minimum * MB), max_age)


def filter_files(
    items: Iterable[dict], filters: FileFilters, now: date | None = None
) -> list[dict]:
    """Filtre les gros/anciens fichiers d'un snapshot (doubles non inclus)."""
    today = now or date.today()
    kept: list[dict] = []
    for item in items:
        if filters.matches(
            item.get("path", ""), item.get("size", 0), item.get("modified", ""), today
        ):
            kept.append(item)
    return kept


def filter_duplicate_groups(
    groups: Iterable[dict], filters: FileFilters, now: date | None = None
) -> tuple[list[dict], int, int]:
    """Filtre les groupes calculés ; retourne (groupes, chemins affichés, total).

    Seuls les groupes gardant au moins deux chemins après filtrage sont
    conservés (sinon il n'y a plus de doublon à traiter). ``_source_index``
    permet à l'interface de retrouver le groupe d'origine pour la Corbeille.
    """
    today = now or date.today()
    kept_groups: list[dict] = []
    visible_paths = 0
    total_paths = 0
    for index, group in enumerate(groups):
        paths = [str(item) for item in (group.get("paths") or [])]
        total_paths += len(paths)
        try:
            size = int(group.get("size", 0))
        except (TypeError, ValueError):
            continue
        if size < filters.min_bytes:
            continue
        # Les groupes flous (5.4.0) portent une taille réelle par chemin :
        # un filtre de taille doit utiliser la taille du fichier, pas celle
        # du représentant du groupe.
        sizes = group.get("sizes") if isinstance(group.get("sizes"), dict) else {}
        surviving: list[str] = []
        for path in paths:
            try:
                modified = date.fromtimestamp(os.path.getmtime(path))
            except OSError:
                continue  # fichier disparu depuis le scan : on n'invente rien
            try:
                path_size = int(sizes.get(path, size))
            except (TypeError, ValueError):
                continue
            if path_size < filters.min_bytes:
                continue
            if filters.matches(path, path_size, modified, today):
                surviving.append(path)
        if len(surviving) < 2:
            continue
        clone = dict(group)
        clone["paths"] = surviving
        clone["count"] = len(surviving)
        clone["_source_index"] = index
        kept_groups.append(clone)
        visible_paths += len(surviving)
    return kept_groups, visible_paths, total_paths
