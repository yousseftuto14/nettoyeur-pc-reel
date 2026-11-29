"""Réparation locale des fichiers de réglages corrompus (5.9.0).

Au démarrage, les fichiers sont contrôlés en lecture seule et toute corruption
est journalisée : aucune restauration n'est faite sans confirmation explicite.
Dans Outils, l'utilisateur peut analyser l'état, choisir une sauvegarde locale
datée puis restaurer. Une copie de l'état courant est toujours faite avant
l'écriture, même si le fichier est illisible.

Périmètre strict : settings.json, profiles.json, widgets.json,
protected_apps.json et task_labels.json. ``clean_history.json`` et tout autre
historique ne sont jamais écrits ni supprimés. Écriture atomique sous verrou.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from pathlib import Path

from . import config
from .utils import log

_LOCK = threading.RLock()  # réentrant : backup_current() est appelé depuis repair()
_DATED_DIR_RE = re.compile(r"^\d{8}-\d{6}(?:-\d+)?$")

# Clé publique -> (chemin attendu, type JSON racine attendu).
FILES: dict[str, tuple[Path, type]] = {
    "settings.json": (config.SETTINGS_FILE, dict),
    "profiles.json": (config.PROFILES_FILE, list),
    "widgets.json": (config.WIDGETS_FILE, list),
    "protected_apps.json": (config.WHITELIST_FILE, list),
    "task_labels.json": (config.TASK_LABELS_FILE, dict),
}
BACKUP_ROOTS = (config.REPAIR_BACKUP_DIR, config.BACKUP_DIR / "preferences")


def _structure_ok(key: str, data) -> bool:
    """Valide la structure minimale réellement utilisée par chaque module."""
    _path, expected = FILES[key]
    if not isinstance(data, expected):
        return False
    if key == "profiles.json":
        return all(
            isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and isinstance(item.get("task_ids"), list)
            for item in data
        )
    if key == "widgets.json":
        return all(isinstance(item, dict) for item in data)
    if key == "protected_apps.json":
        return all(isinstance(item, str) for item in data)
    if key == "task_labels.json":
        labels = data.get("labels", data)
        if not isinstance(labels, dict):
            return False
        return all(
            isinstance(name, str) and isinstance(value, dict)
            for name, value in labels.items()
        )
    return True


def validate_bytes(key: str, raw: bytes) -> tuple[bool, str]:
    """Retourne ``(valide, raison)`` pour un contenu JSON candidat."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        return False, f"JSON illisible : {exc}"
    if not _structure_ok(key, data):
        return False, "Structure JSON inattendue pour ce fichier."
    return True, ""


def check_file(key: str) -> dict:
    """État réel d'un fichier, sans jamais le modifier."""
    path, _expected = FILES[key]
    exists = path.is_file()
    if not exists:
        return {
            "key": key, "path": str(path), "exists": False, "valid": True,
            "issue": "fichier absent (valeur par défaut utilisée)",
            "backups": list_backups(key),
        }
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return {
            "key": key, "path": str(path), "exists": True, "valid": False,
            "issue": f"lecture impossible : {exc}", "backups": list_backups(key),
        }
    valid, issue = validate_bytes(key, raw)
    return {
        "key": key, "path": str(path), "exists": True, "valid": valid,
        "issue": "" if valid else issue, "backups": list_backups(key),
    }


def scan() -> list[dict]:
    """Contrôle en lecture seule des cinq fichiers de réglages."""
    return [check_file(key) for key in FILES]


def startup_check() -> list[dict]:
    """Contrôle au démarrage : journalise les corruptions, ne répare rien."""
    issues = [item for item in scan() if item["exists"] and not item["valid"]]
    for item in issues:
        log(
            f"Réparation locale : {item['key']} corrompu ({item['issue']}) — "
            "restauration proposée dans Outils, aucune écriture automatique.",
            "WARNING",
        )
    if not issues:
        log("Réparation locale : réglages lisibles, aucune restauration nécessaire.", "DEBUG")
    return issues


def list_backups(key: str) -> list[dict]:
    """Copies locales datées disponibles pour une clé, la plus récente d'abord."""
    if key not in FILES:
        return []
    found: list[dict] = []
    for root in BACKUP_ROOTS:
        if not root.is_dir():
            continue
        try:
            folders = [item for item in root.iterdir() if item.is_dir() and _DATED_DIR_RE.fullmatch(item.name)]
        except OSError:
            continue
        for folder in folders:
            candidate = folder / key
            if not candidate.is_file():
                continue
            try:
                raw = candidate.read_bytes()
            except OSError:
                continue
            valid, issue = validate_bytes(key, raw)
            found.append(
                {
                    "path": str(candidate),
                    "folder": folder.name,
                    "root": root.name,
                    "date": folder.name,
                    "valid": valid,
                    "issue": issue,
                    "bytes": len(raw),
                }
            )
    found.sort(key=lambda item: (item["valid"], item["date"]), reverse=True)
    return found


def _prune_backups() -> None:
    """Conserve les REPAIR_BACKUP_KEEP copies datées les plus récentes."""
    if not config.REPAIR_BACKUP_DIR.is_dir():
        return
    try:
        folders = sorted(
            (
                item for item in config.REPAIR_BACKUP_DIR.iterdir()
                if item.is_dir() and _DATED_DIR_RE.fullmatch(item.name)
            ),
            key=lambda item: item.name,
            reverse=True,
        )
    except OSError:
        return
    for folder in folders[config.REPAIR_BACKUP_KEEP:]:
        try:
            for child in folder.iterdir():
                if child.is_file():
                    child.unlink()
            folder.rmdir()
        except OSError as exc:
            log(f"Réparation locale : nettoyage de vieille sauvegarde impossible ({exc})", "WARNING")


def _timestamp() -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = config.REPAIR_BACKUP_DIR / stamp
    if target.exists():
        target = config.REPAIR_BACKUP_DIR / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    return target.name


def backup_current(keys=None, reason: str = "sauvegarde avant réparation") -> dict:
    """Copie les fichiers existants avant toute modification ; retourne le manifeste."""
    selected = list(keys) if keys else list(FILES)
    unknown = [key for key in selected if key not in FILES]
    if unknown:
        raise ValueError(f"Clé de réglage inconnue : {unknown[0]}")
    stamp = _timestamp()
    folder = config.REPAIR_BACKUP_DIR / stamp
    copied: list[str] = []
    with _LOCK:
        folder.mkdir(parents=True, exist_ok=True)
        for key in selected:
            path, _expected = FILES[key]
            if not path.is_file():
                continue
            raw = path.read_bytes()
            temporary = folder / f"{key}.tmp"
            temporary.write_bytes(raw)
            temporary.replace(folder / key)
            copied.append(key)
        manifest = {
            "date": datetime.now().astimezone().isoformat(timespec="seconds"),
            "reason": reason,
            "files": copied,
        }
        temporary = folder / "manifest.json.tmp"
        temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(folder / "manifest.json")
    log(f"Réparation locale : {reason} — {len(copied)} fichier(s) copiés dans {folder.name}.")
    _prune_backups()
    return {"folder": str(folder), "date": stamp, "files": copied}


def repair(key: str, backup_path: str | Path) -> dict:
    """Restaure une sauvegarde validée, uniquement si le fichier courant est invalide.

    La confirmation explicite est demandée par l'interface avant cet appel.
    """
    if key not in FILES:
        raise ValueError("Fichier de réglages hors périmètre de réparation.")
    target, _expected = FILES[key]
    source = Path(backup_path).expanduser()
    # Périmètre : uniquement les copies datées sous %APPDATA%\The Golden Clean\backups.
    try:
        source.resolve().relative_to(config.BACKUP_DIR.resolve())
    except ValueError:
        raise ValueError("La sauvegarde doit se trouver dans le dossier des backups locaux.") from None
    if source.name != key or not source.is_file() or source.is_symlink():
        raise ValueError("Copie de sauvegarde invalide pour ce fichier.")
    valid, issue = validate_bytes(key, source.read_bytes())
    if not valid:
        raise ValueError(f"Copie de sauvegarde corrompue : {issue}")

    with _LOCK:
        current = check_file(key)
        if current["valid"] and current["exists"]:
            raise ValueError("Réglages actuels valides : aucun écrasement effectué.")
        saved = backup_current([key], reason=f"avant restauration de {key}")
        temporary = Path(str(target) + ".tmp")
        temporary.write_bytes(source.read_bytes())
        temporary.replace(target)
    log(
        f"Réparation locale : {key} restauré depuis {source} "
        f"(sauvegarde préalable {saved['date']}). Historique de nettoyage intact."
    )
    return {
        "ok": True,
        "key": key,
        "source": str(source),
        "backup_before": saved,
        "check": check_file(key),
    }
