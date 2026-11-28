"""Liste personnelle d'applications que Youssef veut toujours garder ouvertes."""

from __future__ import annotations

import json

from . import config
from .utils import log


def load_whitelist() -> set[str]:
    try:
        if config.WHITELIST_FILE.exists():
            data = json.loads(config.WHITELIST_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return {str(item).lower() for item in data}
    except Exception as exc:
        log(f"Lecture liste protégée : {exc}", "WARNING")
    return set()


def save_whitelist(names: set[str]) -> None:
    try:
        config.ensure_app_dirs()
        config.WHITELIST_FILE.write_text(
            json.dumps(sorted(names), indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except Exception as exc:
        log(f"Écriture liste protégée : {exc}", "WARNING")


def add(name: str) -> bool:
    names = load_whitelist()
    added = name.strip().lower() not in names
    names.add(name.strip().lower())
    save_whitelist(names)
    if added:
        log(f"Application protégée ajoutée : {name}")
    return added


def remove(name: str) -> None:
    names = load_whitelist()
    names.discard(name.strip().lower())
    save_whitelist(names)
    log(f"Application protégée retirée : {name}")


def is_protected(name: str) -> bool:
    return name.strip().lower() in load_whitelist()
