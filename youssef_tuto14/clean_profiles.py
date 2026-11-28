"""Profils de nettoyage personnalisés (stockage JSON atomique).

Un profil est une paire ``{"name": str, "task_ids": [str, ...]}``. Les IDs
sont validés contre ``cleaner.get_tasks()`` : aucun identifiant inconnu n'est
accepté, aucun profil ne peut lancer quoi que ce soit tout seul. Le fichier
reste dans %APPDATA%\\The Golden Clean\\profiles.json.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Iterable

from . import config, cleaner
from .utils import log

PROFILES_FILE: Path = config.PROFILES_FILE
MAX_NAME_LENGTH = 80
MAX_PROFILES = 100
MAX_TASKS_PER_PROFILE = len(cleaner.get_tasks())
_LOCK = threading.Lock()


def _validate_name(name) -> str:
    text = str(name or "").strip()
    if not text:
        raise ValueError("Le nom du profil ne peut pas être vide.")
    if len(text) > MAX_NAME_LENGTH:
        raise ValueError(f"Le nom du profil ne peut pas dépasser {MAX_NAME_LENGTH} caractères.")
    return text


def _known_task_ids() -> set[str]:
    return {task.id for task in cleaner.get_tasks()}


def _validate_task_ids(task_ids: Iterable, known: set[str] | None = None) -> list[str]:
    if isinstance(task_ids, (str, bytes)) or not isinstance(task_ids, Iterable):
        raise ValueError("La liste des tâches du profil est invalide.")
    allowed = known if known is not None else _known_task_ids()
    result: list[str] = []
    for value in task_ids:
        if not isinstance(value, str):
            raise ValueError("Les identifiants de tâches doivent être des chaînes.")
        task_id = value.strip()
        if task_id not in allowed:
            raise ValueError(f"Tâche inconnue : {value!r}.")
        if task_id not in result:  # déduplication sans réordonner
            result.append(task_id)
    if len(result) > MAX_TASKS_PER_PROFILE:
        raise ValueError("Trop de tâches pour un profil.")
    return result


def load() -> list[dict]:
    """Retourne les profils valides ; fichier absent ou cassé = liste vide."""
    try:
        if not PROFILES_FILE.exists():
            return []
        data = json.loads(PROFILES_FILE.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(data, list):
            return []
        known = _known_task_ids()
        profiles: list[dict] = []
        seen: set[str] = set()
        for item in data:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            if not name or len(name) > MAX_NAME_LENGTH:
                continue
            key = name.casefold()
            if key in seen:
                continue
            raw_ids = item.get("task_ids")
            if not isinstance(raw_ids, list):
                continue
            try:
                task_ids = _validate_task_ids(raw_ids, known)
            except ValueError:
                continue
            # On conserve les champs inconnus : un profil importé plus riche
            # n'est pas appauvri par une simple relecture.
            entry = dict(item)
            entry["name"] = name
            entry["task_ids"] = task_ids
            seen.add(key)
            profiles.append(entry)
        return profiles[:MAX_PROFILES]
    except Exception as exc:
        log(f"Lecture profils de nettoyage : {exc}", "WARNING")
        return []


def save_profiles(profiles: list[dict]) -> None:
    """Écriture atomique de la liste complète (usage interne / import)."""
    try:
        config.ensure_app_dirs()
        temporary = Path(str(PROFILES_FILE) + ".tmp")
        temporary.write_text(
            json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(PROFILES_FILE)
    except Exception as exc:
        log(f"Écriture profils de nettoyage : {exc}", "WARNING")


def list_profiles() -> list[dict]:
    """Liste des profils (copies) : ``[{"name": ..., "task_ids": [...]}, ...]``."""
    with _LOCK:
        return [
            {"name": str(item.get("name", "")), "task_ids": list(item.get("task_ids", []))}
            for item in load()
        ]


def get_profile(name: str) -> dict | None:
    """Retourne une copie du profil portant ce nom (comparaison insensible à la casse)."""
    target = str(name or "").strip().casefold()
    if not target:
        return None
    with _LOCK:
        for item in load():
            if str(item.get("name", "")).strip().casefold() == target:
                return {
                    "name": str(item.get("name", "")),
                    "task_ids": list(item.get("task_ids", [])),
                }
    return None


def save_profile(name, task_ids: Iterable) -> bool:
    """Crée ou remplace un profil. Lève ``ValueError`` si nom/IDs sont invalides.

    Le profil n'est qu'une sélection enregistrée : cette fonction ne lance
    jamais de nettoyage.
    """
    clean_name = _validate_name(name)
    ids = _validate_task_ids(task_ids)
    with _LOCK:
        profiles = load()
        index = next(
            (
                i for i, item in enumerate(profiles)
                if str(item.get("name", "")).strip().casefold() == clean_name.casefold()
            ),
            None,
        )
        entry = {"name": clean_name, "task_ids": ids}
        if index is None:
            if len(profiles) >= MAX_PROFILES:
                raise ValueError(f"Nombre maximum de profils atteint ({MAX_PROFILES}).")
            profiles.append(entry)
        else:
            # Fusion : les champs inconnus d'un profil importé sont conservés.
            profiles[index] = {**profiles[index], **entry}
        save_profiles(profiles)
    log(f"Profil enregistré : {clean_name} ({len(ids)} tâche(s)).")
    return True


def delete_profile(name) -> bool:
    """Supprime un profil ; retourne ``False`` s'il n'existait pas."""
    target = str(name or "").strip().casefold()
    if not target:
        return False
    with _LOCK:
        profiles = load()
        remaining = [
            item for item in profiles
            if str(item.get("name", "")).strip().casefold() != target
        ]
        if len(remaining) == len(profiles):
            return False
        save_profiles(remaining)
    log(f"Profil supprimé : {str(name).strip()}")
    return True
