"""Préférences persistantes de The Golden Clean."""

from __future__ import annotations

import json
from datetime import date

from . import config
from .utils import log


DEFAULTS = {
    "auto_clean": False,
    "last_auto_clean": "",
    "show_widgets_on_start": True,
}


def load() -> dict:
    try:
        if config.SETTINGS_FILE.exists():
            data = json.loads(config.SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                merged = dict(DEFAULTS)
                merged.update(data)
                return merged
    except Exception as exc:
        log(f"Lecture préférences : {exc}", "WARNING")
    return dict(DEFAULTS)


def save(data: dict) -> None:
    try:
        config.ensure_app_dirs()
        config.SETTINGS_FILE.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except Exception as exc:
        log(f"Écriture préférences : {exc}", "WARNING")


def should_auto_clean() -> bool:
    data = load()
    return bool(data.get("auto_clean")) and data.get("last_auto_clean") != date.today().isoformat()


def mark_auto_clean_done() -> None:
    data = load()
    data["last_auto_clean"] = date.today().isoformat()
    save(data)
