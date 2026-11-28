"""Historique réel des espaces libérés par les nettoyages.

Chaque entrée provient exclusivement d'un ``CleaningResult`` produit par
``cleaner.clean_task`` / ``cleaner.clean_tasks`` : aucune valeur estimée ou
inventée n'est écrite ici. Le fichier reste dans %APPDATA%\\The Golden Clean.
"""

from __future__ import annotations

import json
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from . import config
from .utils import log

if TYPE_CHECKING:  # évite un import circulaire avec cleaner
    from .cleaner import CleaningResult

HISTORY_FILE: Path = config.CLEAN_HISTORY_FILE
MAX_ENTRIES = 300
_LOCK = threading.Lock()


def load() -> list[dict]:
    """Retourne les entrées valides, ou une liste vide si le fichier est cassé."""
    try:
        if not HISTORY_FILE.exists():
            return []
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8", errors="replace"))
        entries = data.get("entries") if isinstance(data, dict) else data
        if not isinstance(entries, list):
            return []
        clean: list[dict] = []
        for item in entries:
            if not isinstance(item, dict):
                continue
            try:
                freed = int(item.get("freed_bytes", 0))
            except (TypeError, ValueError):
                continue
            if freed < 0:
                continue
            try:
                deleted = max(0, int(item.get("deleted_count", 0) or 0))
                tasks = max(0, int(item.get("tasks", 0) or 0))
            except (TypeError, ValueError):
                deleted, tasks = 0, 0
            clean.append(
                {
                    "timestamp": str(item.get("timestamp", ""))[:32],
                    "freed_bytes": freed,
                    "deleted_count": deleted,
                    "tasks": tasks,
                    "source": str(item.get("source", "nettoyage"))[:64],
                }
            )
        return clean
    except Exception as exc:
        log(f"Lecture historique de nettoyage : {exc}", "WARNING")
        return []


def save_entries(entries: list[dict]) -> None:
    """Écriture atomique (fichier temporaire puis remplacement)."""
    try:
        config.ensure_app_dirs()
        temporary = Path(str(HISTORY_FILE) + ".tmp")
        temporary.write_text(
            json.dumps({"version": 1, "entries": entries}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(HISTORY_FILE)
    except Exception as exc:
        log(f"Écriture historique de nettoyage : {exc}", "WARNING")


def record(results: list["CleaningResult"], source: str = "nettoyage") -> None:
    """Ajoute une entrée issue de résultats de nettoyage réels."""
    if not results:
        return
    freed = sum(int(item.freed_bytes) for item in results)
    deleted = sum(int(item.deleted_count) for item in results)
    with _LOCK:
        entries = load()
        entries.append(
            {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "freed_bytes": max(0, freed),
                "deleted_count": max(0, deleted),
                "tasks": len(results),
                "source": str(source)[:64],
            }
        )
        save_entries(entries[-MAX_ENTRIES:])
    log(f"Historique : opération enregistrée ({freed} octets libérés).", "DEBUG")


def cumulative_points() -> list[dict]:
    """Série chronologique cumulée : {timestamp, freed_bytes, cumulative}."""
    total = 0
    points: list[dict] = []
    for entry in load():
        total += entry["freed_bytes"]
        points.append(
            {
                "timestamp": entry["timestamp"],
                "freed_bytes": entry["freed_bytes"],
                "cumulative": total,
            }
        )
    return points


def total_freed() -> int:
    """Total réellement libéré (octets), calculé depuis l'historique."""
    return sum(entry["freed_bytes"] for entry in load())


def _entry_day(entry: dict) -> date | None:
    """Extrait la date d'une entrée, sans jamais inventer de valeur."""
    raw = str(entry.get("timestamp", ""))
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw[:19] if fmt != "%Y-%m-%d" else raw[:10], fmt).date()
        except (ValueError, TypeError):
            continue
    return None


def stats_30_days(days: int | None = None, category_resolver=None) -> dict:
    """Statistiques réelles sur les N derniers jours (30 par défaut).

    Lecture sous verrou, aucune valeur estimée. ``category_resolver`` reçoit
    le champ ``source`` d'une entrée et retourne une catégorie connue, ou
    ``None`` si la ventilation n'est pas disponible (opérations groupées).
    """
    window = max(1, int(days or config.STATS_DAYS))
    today = date.today()
    first_day = today - timedelta(days=window - 1)

    with _LOCK:
        entries = load()

    total = operations = deleted = 0
    by_day: dict[str, dict] = {}
    by_category: dict[str, dict] = {}

    for entry in entries:
        day = _entry_day(entry)
        if day is None or day < first_day or day > today:
            continue
        key = day.isoformat()
        freed = max(0, int(entry["freed_bytes"]))
        count = max(0, int(entry.get("deleted_count", 0)))
        total += freed
        operations += 1
        deleted += count
        bucket = by_day.setdefault(key, {"date": key, "freed_bytes": 0, "operations": 0})
        bucket["freed_bytes"] += freed
        bucket["operations"] += 1

        category = category_resolver(entry.get("source", "")) if category_resolver else None
        if category:
            cat_bucket = by_category.setdefault(
                str(category), {"category": str(category), "freed_bytes": 0, "operations": 0}
            )
            cat_bucket["freed_bytes"] += freed
            cat_bucket["operations"] += 1

    daily = [by_day[key] for key in sorted(by_day)]
    cumulative = 0
    points: list[dict] = []
    for item in daily:
        cumulative += item["freed_bytes"]
        points.append(
            {
                "timestamp": item["date"],
                "freed_bytes": item["freed_bytes"],
                "cumulative": cumulative,
            }
        )

    return {
        "days": window,
        "total_freed": total,
        "operations": operations,
        "deleted_count": deleted,
        "active_days": len(daily),
        "by_day": daily,
        "by_category": sorted(
            by_category.values(), key=lambda item: item["freed_bytes"], reverse=True
        ),
        "points": points,
    }
