"""Préférences persistantes de The Golden Clean."""

from __future__ import annotations

import json
import re
from datetime import date

from . import config
from .utils import log


DEFAULTS = {
    "auto_clean": False,
    "last_auto_clean": "",
    "show_widgets_on_start": True,
    # "Light" (Or / Clair), "Dark" (Or / Sombre), "Night" (Bleu Nuit),
    # "Custom" (couleurs choisies par l'utilisateur dans À propos).
    "appearance": "Light",
    "performance_mode": False,  # rendu allégé uniquement, jamais le nettoyage
    "low_ink": False,           # rendu plat sans dégradés/halos/transparences
    "custom_accent": "#B78000",  # or profond (même valeur que la palette Light)
    "custom_bg": "#FAF6EA",      # ivoire clair
    "custom_text": "#3A2E10",    # texte lisible sur l'ivoire
    "font_scale": 1.0,           # 1.0 / 1.15 / 1.30, jamais au-delà
    "kiosk_mode": False,         # plein écran réversible, PAS un verrouillage
    "high_contrast": False,      # contraste renforcé, cumulable avec tous les modes
    "language": "fr",            # "fr" (défaut) ou "ar" ; RTL partiel, voir i18n.py
}

APPEARANCE_MODES = ("Light", "Dark", "Night", "Custom")
FONT_SCALES = (1.0, 1.15, 1.30)
HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
CUSTOM_COLOR_KEYS = ("custom_accent", "custom_bg", "custom_text")


def normalize_appearance(value) -> str:
    """Transforme toute valeur lue dans settings.json en mode connu."""
    text = str(value or "").strip().lower().replace("_", "-").replace(" ", "-")
    if text in ("custom", "personnalise", "personnalisé", "custom-gold", "sur-mesure"):
        return "Custom"
    if text in ("dark", "sombre", "dark-gold", "sombre-or", "noir"):
        return "Dark"
    if text in ("night", "nuit", "bleu-nuit", "bleu-nuit-or", "blue-night", "night-blue"):
        return "Night"
    return "Light"


def normalize_hex_color(value, default: str = "") -> str:
    """Valide strictement une couleur ``#RRGGBB`` ; sinon retourne ``default``."""
    text = str(value or "").strip()
    return text if HEX_COLOR.fullmatch(text) else str(default or "")


def get_custom_colors() -> dict:
    """Retourne les trois couleurs du thème Custom (toujours valides)."""
    data = load()
    return {
        key: normalize_hex_color(data.get(key), DEFAULTS[key])
        for key in CUSTOM_COLOR_KEYS
    }


def set_custom_colors(accent, bg, text) -> dict:
    """Persiste les couleurs Custom après validation stricte (#RRGGBB)."""
    values = {
        "custom_accent": normalize_hex_color(accent, DEFAULTS["custom_accent"]),
        "custom_bg": normalize_hex_color(bg, DEFAULTS["custom_bg"]),
        "custom_text": normalize_hex_color(text, DEFAULTS["custom_text"]),
    }
    data = load()
    data.update(values)
    save(data)
    return values


def normalize_font_scale(value) -> float:
    """Ramène une valeur lue dans settings.json à 1.0, 1.15 ou 1.30."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 1.0
    if not 0.5 <= number <= 2.0:
        return 1.0
    return min(FONT_SCALES, key=lambda allowed: abs(allowed - number))


def get_font_scale() -> float:
    """Facteur de taille des polices persistant."""
    return normalize_font_scale(load().get("font_scale", 1.0))


def set_font_scale(value) -> float:
    """Persiste le facteur et retourne la valeur normalisée."""
    scale = normalize_font_scale(value)
    data = load()
    data["font_scale"] = scale
    save(data)
    return scale


def get_kiosk_mode() -> bool:
    """Mode kiosque (plein écran réversible) persistant."""
    return bool(load().get("kiosk_mode", False))


def set_kiosk_mode(enabled: bool) -> bool:
    """Persiste le mode kiosque et retourne son nouvel état."""
    value = bool(enabled)
    data = load()
    data["kiosk_mode"] = value
    save(data)
    return value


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


def get_high_contrast() -> bool:
    """Contraste renforcé persistant (cumulable avec les 4 modes)."""
    return bool(load().get("high_contrast", False))


def set_high_contrast(enabled: bool) -> bool:
    """Persiste le contraste renforcé et retourne son nouvel état."""
    value = bool(enabled)
    data = load()
    data["high_contrast"] = value
    save(data)
    return value


def normalize_language(value) -> str:
    """N'accepte que ``fr`` et ``ar`` ; le français reste le défaut."""
    text = str(value or "").strip().lower()
    if text in ("ar", "arabe", "arabic", "العربية"):
        return "ar"
    return "fr"


def get_language() -> str:
    """Langue persistante de l'interface (fr par défaut)."""
    return normalize_language(load().get("language", "fr"))


def set_language(lang: str) -> str:
    """Persiste la langue et retourne la valeur normalisée."""
    value = normalize_language(lang)
    data = load()
    data["language"] = value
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
