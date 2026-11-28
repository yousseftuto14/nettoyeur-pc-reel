"""Recherche globale en lecture seule dans les données locales de l'application.

Sources interrogées : journal, historique de nettoyage, profils, tâches de
nettoyage, applications protégées et clés de réglages. Aucune source n'est
modifiée : ce module ne fait que lire puis renvoyer des extraits réels sous la
forme ``{"source", "title", "snippet", "target_view"}``.

Un fichier absent, illisible ou encodé autrement en UTF-8 est ignoré sans
faire échouer la recherche (les octets invalides sont remplacés).
"""

from __future__ import annotations

import json
from pathlib import Path

from . import clean_history, clean_profiles, cleaner, config, settings
from .utils import log

MAX_RESULTS = 200
MAX_PER_SOURCE = 40
MAX_SNIPPET = 180
MAX_LOG_BYTES = 2 * 1024 * 1024

SOURCE_LOG = "Journal"
SOURCE_HISTORY = "Historique de nettoyage"
SOURCE_PROFILES = "Profils"
SOURCE_TASKS = "Tâches de nettoyage"
SOURCE_PROTECTED = "Applications protégées"
SOURCE_SETTINGS = "Réglages"

VIEW_BY_SOURCE = {
    SOURCE_LOG: "log",
    SOURCE_HISTORY: "statistics",
    SOURCE_PROFILES: "cleaning",
    SOURCE_TASKS: "cleaning",
    SOURCE_PROTECTED: "tools",
    SOURCE_SETTINGS: "about",
}


def _tail_text(path: Path, limit: int = MAX_LOG_BYTES) -> str:
    """Lit la fin d'un fichier texte sans le modifier, avec remplacement d'octets."""
    try:
        with path.open("rb") as handle:
            handle.seek(0, 2)
            size = handle.tell()
            handle.seek(max(0, size - limit))
            return handle.read().decode("utf-8", errors="replace")
    except (OSError, ValueError) as exc:
        log(f"Recherche globale : lecture de {path.name} impossible ({exc})", "WARNING")
        return ""


def _snippet(value, needle: str = "") -> str:
    """Extrait lisible et borné d'une valeur réelle (jamais inventée)."""
    text = " ".join(str(value or "").split())
    if len(text) > MAX_SNIPPET:
        # On garde de préférence la portion où se trouve le terme cherché.
        index = text.casefold().find(needle.casefold()) if needle else -1
        if index > MAX_SNIPPET // 2:
            start = min(index - 30, len(text) - MAX_SNIPPET)
            text = "…" + text[start : start + MAX_SNIPPET]
        else:
            text = text[:MAX_SNIPPET] + "…"
    return text


def _matches(needle: str, *values) -> bool:
    return any(needle in str(value or "").casefold() for value in values)


def _result(source: str, title, snippet) -> dict:
    return {
        "source": source,
        "title": _snippet(title),
        "snippet": _snippet(snippet),
        "target_view": VIEW_BY_SOURCE[source],
    }


def _from_log(needle: str) -> list[dict]:
    if not config.LOG_FILE.exists():
        return []
    results: list[dict] = []
    for raw in reversed(_tail_text(config.LOG_FILE).splitlines()):
        line = raw.strip()
        if not line or not _matches(needle, line):
            continue
        results.append(
            _result(SOURCE_LOG, line.split("] ", 2)[-1][:80] or line, line)
        )
        if len(results) >= MAX_PER_SOURCE:
            break
    return results


def _from_history(needle: str) -> list[dict]:
    try:
        entries = clean_history.load()
    except Exception as exc:
        log(f"Recherche globale : historique indisponible ({exc})", "WARNING")
        return []
    results: list[dict] = []
    for entry in reversed(entries):
        stamp = str(entry.get("timestamp", ""))
        source = str(entry.get("source", ""))
        freed = int(entry.get("freed_bytes", 0))
        deleted = int(entry.get("deleted_count", 0))
        detail = (
            f"{stamp} · {source} · {freed} octets libérés · "
            f"{deleted} élément(s) supprimé(s)"
        )
        if not _matches(needle, detail):
            continue
        results.append(_result(SOURCE_HISTORY, stamp or source, detail))
        if len(results) >= MAX_PER_SOURCE:
            break
    return results


def _from_profiles(needle: str) -> list[dict]:
    try:
        profiles = clean_profiles.list_profiles()
    except Exception as exc:
        log(f"Recherche globale : profils indisponibles ({exc})", "WARNING")
        return []
    results: list[dict] = []
    for profile in profiles:
        name = str(profile.get("name", ""))
        task_ids = [str(item) for item in profile.get("task_ids", [])]
        detail = f"Profil « {name} » : {', '.join(task_ids) or 'aucune tâche'}"
        if not _matches(needle, detail):
            continue
        results.append(_result(SOURCE_PROFILES, name, detail))
        if len(results) >= MAX_PER_SOURCE:
            break
    return results


def _from_tasks(needle: str) -> list[dict]:
    try:
        tasks = cleaner.get_tasks()
    except Exception as exc:
        log(f"Recherche globale : tâches indisponibles ({exc})", "WARNING")
        return []
    results: list[dict] = []
    for task in tasks:
        detail = (
            f"{task.id} · {task.category} · {task.description}"
            + (" · prudence" if task.caution else "")
        )
        if not _matches(needle, task.name, task.id, detail):
            continue
        results.append(_result(SOURCE_TASKS, task.name, detail))
        if len(results) >= MAX_PER_SOURCE:
            break
    return results


def _protected_names() -> list[str]:
    """Noms réellement enregistrés dans protected_apps.json (liste ou objet)."""
    path = config.WHITELIST_FILE
    if not path.exists():
        return []
    try:
        data = json.loads(_tail_text(path))
        values = data.get("protected", data) if isinstance(data, dict) else data
        if isinstance(values, list):
            return [str(item) for item in values if str(item).strip()]
        if isinstance(values, dict):
            return [str(item) for item in values if str(item).strip()]
    except (OSError, ValueError, TypeError) as exc:
        log(f"Recherche globale : liste protégée illisible ({exc})", "WARNING")
    return []


def _from_protected(needle: str) -> list[dict]:
    results: list[dict] = []
    for name in _protected_names():
        if not _matches(needle, name):
            continue
        results.append(_result(SOURCE_PROTECTED, name, f"Application protégée : {name}"))
        if len(results) >= MAX_PER_SOURCE:
            break
    return results


def _from_settings(needle: str) -> list[dict]:
    try:
        current = settings.load()
    except Exception as exc:
        log(f"Recherche globale : réglages indisponibles ({exc})", "WARNING")
        return []
    results: list[dict] = []
    for key in sorted(set(settings.DEFAULTS) | set(current)):
        value = current.get(key, settings.DEFAULTS.get(key))
        rendered = value if isinstance(value, (str, int, float, bool)) else json.dumps(
            value, ensure_ascii=False, sort_keys=True
        )
        detail = f"{key} = {rendered}"
        if not _matches(needle, detail):
            continue
        results.append(_result(SOURCE_SETTINGS, key, detail))
        if len(results) >= MAX_PER_SOURCE:
            break
    return results


def search(query: str, limit: int = MAX_RESULTS) -> list[dict]:
    """Retourne jusqu'à ``limit`` résultats réels correspondant à ``query``.

    Une requête vide retourne une liste vide (aucune donnée n'est inventée).
    Les résultats sont triés par source puis par ordre de lecture, avec un
    plafond global de 200 entrées.
    """
    needle = str(query or "").strip().casefold()
    if not needle:
        return []
    cap = max(0, min(int(limit or MAX_RESULTS), MAX_RESULTS))
    if cap == 0:
        return []

    batches = (
        _from_log(needle),
        _from_history(needle),
        _from_profiles(needle),
        _from_tasks(needle),
        _from_protected(needle),
        _from_settings(needle),
    )
    results: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for batch in batches:
        for item in batch:
            key = (item["source"], item["title"], item["snippet"])
            if key in seen:
                continue
            seen.add(key)
            results.append(item)
            if len(results) >= cap:
                return results
    return results
