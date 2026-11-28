"""Suggestions contextuelles de nettoyage, strictement factuelles.

Les suggestions sont dérivées de données réellement disponibles : heure
locale, espace libre du disque de l'application, historique
``clean_history.json`` et favoris enregistrés. Aucun octet, aucune date et
aucune tâche ne sont inventés : un champ absent reste explicitement « aucun »
ou « non fourni ». Ce module ne NETTOIE RIEN : il ne fait que proposer des
identifiants de tâches que l'utilisateur doit cocher lui-même.
"""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from . import clean_history, config, task_labels, utils

SAFE_FALLBACK_ID = "temp_user"


def _disk_snapshot() -> dict:
    """Espace libre réel du volume qui héberge %APPDATA% (aucune estimation)."""
    try:
        anchor = Path(config.APP_DATA).anchor or Path.home().anchor
        usage = shutil.disk_usage(anchor)
        free, total = int(usage.free), int(usage.total)
    except (OSError, ValueError):
        free, total = 0, 0
    ratio = (free / total) if total else 0.0
    return {
        "free_bytes": free,
        "total_bytes": total,
        "free_ratio": ratio,
        "low": bool(total and (
            ratio < config.FREE_SPACE_LOW_RATIO
            or free < config.FREE_SPACE_LOW_BYTES
        )),
    }


def snapshot(tasks=None, favorite_ids=None, now=None) -> dict:
    """État réel affichable : heure, espace, historique et favoris."""
    entries = clean_history.load()
    hour = datetime.now().hour if now is None else int(now.hour)
    distribution = clean_history.hourly_distribution()
    by_hour = distribution.get("by_hour") or []
    hour_operations = 0
    for bucket in by_hour:
        if int(bucket.get("hour", -1)) == hour:
            hour_operations = int(bucket.get("operations", 0))
            break
    favorites = [str(item) for item in (favorite_ids or [])]
    return {
        "hour": hour,
        "hour_operations": hour_operations,
        "history_count": len(entries),
        "last_cleaning": str(entries[-1].get("timestamp", "")) if entries else "",
        "favorite_count": len(favorites),
        "disk": _disk_snapshot(),
        "tasks": list(tasks or []),
        "favorites": favorites,
    }


def _display_name(task) -> str:
    """Nom éventuellement personnalisé, jamais l'identifiant technique."""
    name, _color = task_labels.label_for(task)
    return name


def _safe_defaults(tasks: list) -> list:
    """Tâches sûres activées par défaut, sans privilège ni caution."""
    return [
        task for task in tasks
        if getattr(task, "enabled_by_default", False)
        and not getattr(task, "requires_admin", False)
        and not getattr(task, "caution", False)
    ]


def _add(suggestions: list[dict], seen: set[str], task, reason: str) -> None:
    task_id = str(getattr(task, "id", ""))
    if not task_id or task_id in seen:
        return
    seen.add(task_id)
    suggestions.append(
        {
            "task_id": task_id,
            "name": _display_name(task),
            "reason": reason,
        }
    )


def build(tasks=None, favorite_ids=None, now=None) -> dict:
    """Construit jusqu'à ``config.SUGGESTION_COUNT`` suggestions lisibles.

    Chaque suggestion identifie une tâche réelle du moteur ``cleaner`` et
    indique la donnée qui l'a motivée. Aucune case n'est cochée ici.
    """
    all_tasks = list(tasks or [])
    state = snapshot(all_tasks, favorite_ids, now)
    known = {str(getattr(task, "id", "")): task for task in all_tasks}
    suggestions: list[dict] = []
    seen: set[str] = set()
    favorites = [known[item] for item in state["favorites"] if item in known]

    for task in favorites[:2]:
        _add(
            suggestions, seen, task,
            "Suggestion basée sur un favori enregistré "
            f"({state['favorite_count']} favori(s) dans favorite_tasks.json).",
        )

    if state["last_cleaning"]:
        reason = (
            "Suggestion basée sur le dernier nettoyage réellement enregistré "
            f"le {state['last_cleaning']} (clean_history.json)."
        )
    else:
        reason = (
            "Suggestion basée sur l'absence de nettoyage enregistré "
            "dans clean_history.json."
        )
    for task in _safe_defaults(all_tasks):
        if len(suggestions) >= config.SUGGESTION_COUNT:
            break
        _add(suggestions, seen, task, reason)

    disk = state["disk"]
    if disk["total_bytes"]:
        space_text = (
            f"{utils.format_size(disk['free_bytes'])} libres sur "
            f"{utils.format_size(disk['total_bytes'])}"
        )
        space_reason = (
            "Suggestion basée sur l'espace libre réel constaté "
            f"({space_text}, soit {disk['free_ratio']:.0%}); "
            f"heure actuelle {state['hour']:02d} h, "
            f"{state['hour_operations']} opération(s) réelle(s) enregistrée(s) à cette heure."
        )
        if not disk["low"]:
            space_reason += " Espace normal : aucune urgence signalée."
        for task in _safe_defaults(all_tasks):
            if len(suggestions) >= config.SUGGESTION_COUNT:
                break
            _add(suggestions, seen, task, space_reason)

    if not suggestions:
        task = known.get(SAFE_FALLBACK_ID)
        if task is None and all_tasks:
            task = all_tasks[0]
        if task is not None:
            _add(
                suggestions, seen, task,
                f"Suggestion basée sur l'heure actuelle ({state['hour']:02d} h) "
                "et sur les tâches sûres du moteur de nettoyage.",
            )
    state["suggestions"] = suggestions[: config.SUGGESTION_COUNT]
    return state


def summary_text(state: dict) -> str:
    """Présentation honnête des données utilisées, sans chiffre fabriqué."""
    disk = state.get("disk", {})
    space = (
        f"{utils.format_size(int(disk.get('free_bytes', 0)))} libres sur "
        f"{utils.format_size(int(disk.get('total_bytes', 0)))}"
        if disk.get("total_bytes") else "espace libre non disponible"
    )
    last = state.get("last_cleaning") or "aucun nettoyage enregistré"
    return "\n".join(
        (
            f"Suggestions basées sur des données réelles : {space} · "
            f"dernier nettoyage : {last} · "
            f"{state.get('favorite_count', 0)} favori(s) · "
            f"{state.get('hour', 0):02d} h : "
            f"{state.get('hour_operations', 0)} opération(s) enregistrée(s).",
            "Aucune action automatique : sélectionne explicitement les tâches à nettoyer.",
        )
    )
