"""Historique persistant des versions installées (une entrée par version)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import config
from .utils import log

HISTORY_FILE = config.APP_DATA / "version_history.json"


def load_history() -> list[dict]:
    """Lit l'historique ; retourne une liste propre même si le fichier est cassé."""
    try:
        if not HISTORY_FILE.exists():
            return []
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(data, list):
            return []
        entries: list[dict] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            version = str(item.get("version", "")).strip()
            if not version:
                continue
            entries.append({"version": version, "date": str(item.get("date", "")).strip()})
        return entries
    except Exception as exc:
        log(f"Lecture historique des versions : {exc}", "WARNING")
        return []


def record_current_version(version: str | None = None) -> list[dict]:
    """Enregistre la version courante au démarrage, sans doublon."""
    config.ensure_app_dirs()
    name = str(version or config.VERSION).strip()
    entries = load_history()
    if any(entry["version"] == name for entry in entries):
        return entries
    entries.append(
        {"version": name, "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    )
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(str(HISTORY_FILE) + ".tmp")
        temporary.write_text(
            json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(HISTORY_FILE)
        log(f"Historique des versions : {name} ajoutée.")
    except Exception as exc:
        log(f"Écriture historique des versions : {exc}", "WARNING")
    return entries
