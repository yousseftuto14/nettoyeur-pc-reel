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
    # "Light" (Or / Clair), "Dark" (Or / Sombre), "Night" (Bleu Nuit)
    "appearance": "Light",
    "performance_mode": False,  # rendu allégé uniquement, jamais le nettoyage
    "low_ink": False,           # rendu plat sans dégradés/halos/transparences
}

APPEARANCE_MODES = ("Light", "Dark", "Night")


def normalize_appearance(value) -> str:
    """Transforme toute valeur lue dans settings.json en mode connu."""
    text = str(value or "").strip().lower().replace("_", "-").replace(" ", "-")
    if text in ("dark", "sombre", "dark-gold", "sombre-or", "noir"):
        return "Dark"
    if text in ("night", "nuit", "bleu-nuit", "bleu-nuit-or", "blue-night", "night-blue"):
        return "Night"
    return "Light"


def get_appearance() -> str:
    """Retourne l'apparence persistée (toujours un des APPEARANCE_MODES)."""
    return normalize_appearance(load().get("appearance"))


def set_appearance(mode: str) -> str:
    """Persiste l'apparence et retourne la valeur normalisée."""
    value = normalize_appearance(mode)
    data = load()
    data["appearance"] = value
    save(data)
    return value


def get_performance_mode() -> bool:
    """Mode performance (rendu allégé) persistant."""
    return bool(load().get("performance_mode", False))


def set_performance_mode(enabled: bool) -> bool:
    """Persiste le mode performance et retourne son nouvel état."""
    value = bool(enabled)
    data = load()
    data["performance_mode"] = value
    save(data)
    return value


def get_low_ink() -> bool:
    """Mode faible encre (rendu plat) persistant."""
    return bool(load().get("low_ink", False))


def set_low_ink(enabled: bool) -> bool:
    """Persiste le mode faible encre et retourne son nouvel état."""
    value = bool(enabled)
    data = load()
    data["low_ink"] = value
    save(data)
    return value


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
