"""Étiquettes personnalisées des tâches et catégories de nettoyage.

Fichier : ``%APPDATA%\\The Golden Clean\\task_labels.json``.

Seuls l'affichage est personnalisé : les identifiants techniques des tâches,
leurs chemins, la whitelist et le moteur de nettoyage restent intactes. Les
clés sont soit un identifiant de tâche connu, soit ``category:<catégorie>``.
Chaque valeur est un couple ``{"name": ..., "color": "#RRGGBB"}`` ; un champ
vide signifie « garder la valeur d'origine ». Écriture atomique sous verrou,
validation stricte de la longueur, des caractères et de la couleur.
Aucun réseau, aucune télémétrie, aucune dépendance tierce.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from . import config
from .utils import log

LABELS_FILE = config.TASK_LABELS_FILE
CATEGORY_PREFIX = "category:"
TASK_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
CATEGORY_KEY_RE = re.compile(r"^[A-Za-zÀ-ÿ0-9 _-]{1,60}$")
# Ni balise HTML, ni séparateur de script/CSV, ni retour à la ligne, ni chemin.
NAME_RE = re.compile(r"^[\w\s\-.,()'’À-ÿ]+$", re.UNICODE)
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
MAX_KEYS = config.MAX_LABELLED_KEYS
MAX_CHARS = config.MAX_LABEL_CHARS
FORMAT_VERSION = 1

_LOCK = threading.Lock()


def key_for_task(task_id: str) -> str:
    """Clé de stockage d'une tâche (identifiant technique inchangé)."""
    return str(task_id or "").strip()


def key_for_category(category: str) -> str:
    """Clé de stockage d'une catégorie, dans un espace de noms séparé."""
    return CATEGORY_PREFIX + str(category or "").strip()


def normalize_name(value) -> str:
    """Libellé validé, ou chaîne vide pour conserver le nom d'origine."""
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) > MAX_CHARS or not NAME_RE.fullmatch(text):
        return ""
    return text


def normalize_color(value) -> str:
    """Couleur ``#RRGGBB`` validée, ou chaîne vide pour hériter du thème."""
    text = str(value or "").strip()
    return text if HEX_COLOR_RE.fullmatch(text) else ""


def _valid_key(key: str, known_ids=None, categories=None) -> bool:
    key = str(key or "").strip()
    if key.startswith(CATEGORY_PREFIX):
        category = key[len(CATEGORY_PREFIX):]
        if not CATEGORY_KEY_RE.fullmatch(category):
            return False
        return categories is None or category in {str(item) for item in categories}
    if not TASK_KEY_RE.fullmatch(key):
        return False
    return known_ids is None or key in {str(item) for item in known_ids}


def normalize(raw, known_ids=None, categories=None) -> dict[str, dict]:
    """Dictionnaire ``clé -> {"name", "color"}`` dédupliqué et borné."""
    source = raw.get("labels") if isinstance(raw, dict) and "labels" in raw else raw
    if not isinstance(source, dict):
        return {}
    result: dict[str, dict] = {}
    for raw_key, raw_value in source.items():
        key = str(raw_key or "").strip()
        if len(result) >= MAX_KEYS or not _valid_key(key, known_ids, categories):
            continue
        if not isinstance(raw_value, dict):
            continue
        name = normalize_name(raw_value.get("name"))
        color = normalize_color(raw_value.get("color"))
        if name or color:
            result[key] = {"name": name, "color": color}
    return result


def load(known_ids=None, categories=None) -> dict[str, dict]:
    """Étiquettes persistées ; dictionnaire vide si le fichier est illisible."""
    try:
        if not LABELS_FILE.exists():
            return {}
        data = json.loads(LABELS_FILE.read_text(encoding="utf-8", errors="replace"))
        return normalize(data, known_ids, categories)
    except Exception as exc:
        log(f"Lecture étiquettes personnalisées : {exc}", "WARNING")
        return {}


def save(labels, known_ids=None, categories=None) -> dict[str, dict]:
    """Écrit les étiquettes de façon atomique et retourne la valeur validée."""
    value = normalize(labels, known_ids, categories)
    with _LOCK:
        try:
            config.ensure_app_dirs()
            temporary = Path(str(LABELS_FILE) + ".tmp")
            temporary.write_text(
                json.dumps(
                    {"version": FORMAT_VERSION, "labels": value},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            temporary.replace(LABELS_FILE)
        except Exception as exc:
            log(f"Écriture étiquettes personnalisées : {exc}", "WARNING")
    return value


def set_label(key, name, color, known_ids=None, categories=None) -> dict[str, dict]:
    """Ajoute ou remplace une étiquette ; une valeur invalide est refusée."""
    key = str(key or "").strip()
    if not _valid_key(key, known_ids, categories):
        return load(known_ids, categories)
    clean_name = normalize_name(name)
    clean_color = normalize_color(color)
    if not clean_name and not clean_color:
        return load(known_ids, categories)
    current = load(known_ids, categories)
    current[key] = {"name": clean_name, "color": clean_color}
    return save(current, known_ids, categories)


def clear_label(key, known_ids=None, categories=None) -> dict[str, dict]:
    """Retire une personnalisation et rétablit le libellé d'origine."""
    current = load(known_ids, categories)
    current.pop(str(key or "").strip(), None)
    return save(current, known_ids, categories)


def label_for(task, known_ids=None, categories=None) -> tuple[str, str | None]:
    """Retourne ``(nom affiché, couleur éventuelle)`` pour une tâche."""
    entry = load(known_ids, categories).get(key_for_task(getattr(task, "id", "")))
    if not entry:
        return str(getattr(task, "name", "")), None
    return entry.get("name") or str(getattr(task, "name", "")), entry.get("color") or None


def category_for(category, default_color: str = "", known_ids=None, categories=None):
    """Retourne ``(nom affiché, couleur)`` pour une catégorie connue."""
    entry = load(known_ids, categories).get(key_for_category(category))
    if not entry:
        return str(category), default_color
    return (
        entry.get("name") or str(category),
        entry.get("color") or default_color,
    )
