"""Favoris de nettoyage — stockage local atomique.

Fichier : ``%APPDATA%\\The Golden Clean\\favorite_tasks.json``.

Seuls des identifiants de tâches connus sont conservés. Aucune modification
des tâches elles-mêmes, de la whitelist ou des tâches protégées : ce module
ne touche qu'à une liste d'identifiants, jamais au moteur de nettoyage.
Aucun réseau, aucune télémétrie, aucune dépendance tierce.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from . import config
from .utils import log

FAVORITES_FILE = config.FAVORITES_FILE
TASK_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
MAX_IDS = config.MAX_FAVORITE_TASKS

_LOCK = threading.Lock()


def normalize(value, known_ids=None) -> list[str]:
    """Déduplique et borne une liste d'identifiants (inconnus ignorés)."""
    raw = value if isinstance(value, (list, tuple, set)) else []
    allowed = None if known_ids is None else {str(item) for item in known_ids}
    result: list[str] = []
    for item in raw:
        task_id = str(item or "").strip()
        if not TASK_ID_RE.fullmatch(task_id) or len(result) >= MAX_IDS:
            continue
        if allowed is not None and task_id not in allowed:
            continue
        if task_id not in result:
            result.append(task_id)
    return result


def load(known_ids=None) -> list[str]:
    """Liste des favoris persistés ; liste vide si le fichier est illisible."""
    try:
        if not FAVORITES_FILE.exists():
            return []
        data = json.loads(FAVORITES_FILE.read_text(encoding="utf-8", errors="replace"))
        raw = data.get("favorite_task_ids") if isinstance(data, dict) else data
        return normalize(raw, known_ids)
    except Exception as exc:
        log(f"Lecture favoris de nettoyage : {exc}", "WARNING")
        return []


def save(task_ids, known_ids=None) -> list[str]:
    """Écrit la liste de façon atomique et retourne la valeur normalisée."""
    value = normalize(task_ids, known_ids)
    with _LOCK:
        try:
            config.ensure_app_dirs()
            temporary = Path(str(FAVORITES_FILE) + ".tmp")
            temporary.write_text(
                json.dumps(
                    {"version": 1, "favorite_task_ids": value},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            temporary.replace(FAVORITES_FILE)
        except Exception as exc:
            log(f"Écriture favoris de nettoyage : {exc}", "WARNING")
    return value


def is_favorite(task_id: str, known_ids=None) -> bool:
    """Vrai si l'identifiant figure dans les favoris persistés."""
    return str(task_id or "") in load(known_ids)


def toggle(task_id: str, known_ids=None) -> bool:
    """Ajoute ou retire un favori et retourne son nouvel état."""
    current = load(known_ids)
    key = normalize([task_id], known_ids)
    if not key:
        return False
    if key[0] in current:
        current.remove(key[0])
        save(current, known_ids)
        return False
    save(current + key, known_ids)
    return True


def replace_all(task_ids, known_ids=None) -> list[str]:
    """Remplace la liste complète des favoris (utile après import)."""
    return save(task_ids, known_ids)
