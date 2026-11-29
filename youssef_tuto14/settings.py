"""Préférences persistantes de The Golden Clean."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from . import config, settings_history, utils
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
    # 5.6.0 — fond photo local (chemin absolu) ; "" = aucun fond.
    "photo_background": "",
    "language": "fr",            # "fr" (défaut) ou "ar" ; RTL partiel, voir i18n.py
    # 5.7.0 — accessibilité et sons discrets (jamais de télémétrie).
    "dyslexia_mode": False,      # police espacée, interlignage large, contraste doux
    "sound_enabled": True,       # sons courts de fin d'opération, désactivable
    # 5.8.0 — densité compacte appliquée en place, sans rebuild ni déplacement.
    "compact_mode": False,
    # 5.9.0 — hors ligne forcé : aucun appel réseau automatique (aucune télémétrie).
    "offline_mode": False,
    # 5.4.0 — ordre des cartes du tableau de bord (aucune carte ne peut disparaître)
    "dashboard_order": ["cpu", "ram", "gpu", "net"],
    # 5.4.0 — minuteur de session purement local (aucune action automatique)
    "session_timer_enabled": False,
    "session_timer_minutes": 60,     # 30 / 60 / 90 / 0 = personnalisé
    "session_timer_custom": 45,      # minutes, utilisé quand minutes == 0
    "session_timer_reminder": True,  # propose « nettoyer maintenant », sans rien lancer
}

APPEARANCE_MODES = ("Light", "Dark", "Night", "Custom")
FONT_SCALES = (1.0, 1.15, 1.30)
DASHBOARD_CARD_IDS = ("cpu", "ram", "gpu", "net")
SESSION_PRESETS = (30, 60, 90)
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


def normalize_photo_background(value) -> str:
    """Valide un fond photo : fichier IMAGE local réel, borné et sûr.

    Une valeur absente, distante, corrompue ou devenue introuvable redevient
    ``""`` : l'interface n'affiche jamais un chemin qui n'existe plus.
    """
    text = str(value or "").strip().strip('"')
    if not text or text.lower().startswith(("http://", "https://", "file://")):
        return ""
    try:
        path = Path(text).expanduser()
        if not path.is_file() or path.is_symlink():
            return ""
        if path.suffix.lower() not in config.PHOTO_SUFFIXES:
            return ""
        if path.stat().st_size > config.MAX_PHOTO_BYTES:
            return ""
        if not utils.is_path_safe(path):
            return ""
        return str(path.resolve())
    except (OSError, ValueError):
        return ""


def get_photo_background() -> str:
    """Chemin de l'image de fond persistée (ou chaîne vide)."""
    return normalize_photo_background(load().get("photo_background", ""))


def set_photo_background(path) -> str:
    """Persiste le fond photo après validation ; ``None``/``""`` le retire."""
    value = normalize_photo_background(path)
    data = load()
    data["photo_background"] = value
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


def normalize_dashboard_order(value) -> list[str]:
    """Ordre des cartes : chaque identifiant connu apparaît exactement une fois.

    Les valeurs inconnues sont ignorées, les doublons retirés et les cartes
    manquantes ajoutées à leur position d'origine : aucune carte ne peut
    disparaître de l'interface, même avec un settings.json corrompu.
    """
    raw = value if isinstance(value, (list, tuple)) else []
    result: list[str] = []
    for item in raw:
        key = str(item or "").strip().lower()
        if key in DASHBOARD_CARD_IDS and key not in result:
            result.append(key)
    for key in DASHBOARD_CARD_IDS:
        if key not in result:
            result.append(key)
    return result


def get_dyslexia_mode() -> bool:
    """Mode dyslexie persistant (police lisible et contraste doux)."""
    return bool(load().get("dyslexia_mode", False))


def set_dyslexia_mode(enabled: bool) -> bool:
    """Persiste le mode dyslexie et retourne son nouvel état."""
    value = bool(enabled)
    data = load()
    data["dyslexia_mode"] = value
    save(data)
    return value


def get_sound_enabled() -> bool:
    """Sons discrets persistants (jamais pendant une opération si désactivés)."""
    return bool(load().get("sound_enabled", True))


def set_sound_enabled(enabled: bool) -> bool:
    """Persiste l'activation des sons et retourne leur nouvel état."""
    value = bool(enabled)
    data = load()
    data["sound_enabled"] = value
    save(data)
    return value


def get_offline_mode() -> bool:
    """Mode hors ligne forcé et persistant (aucun réseau automatique)."""
    return bool(load().get("offline_mode", False))


def set_offline_mode(enabled: bool) -> bool:
    """Persiste le mode hors ligne et retourne son nouvel état."""
    value = bool(enabled)
    data = load()
    data["offline_mode"] = value
    save(data, source="mode hors ligne")
    return value


def get_compact_mode() -> bool:
    """Densité compacte persistante (boutons resserrés, cibles conservées)."""
    return bool(load().get("compact_mode", False))


def set_compact_mode(enabled: bool) -> bool:
    """Persiste la densité compacte et retourne son nouvel état."""
    value = bool(enabled)
    data = load()
    data["compact_mode"] = value
    save(data)
    return value


def get_dashboard_order() -> list[str]:
    """Ordre persistant des cartes du tableau de bord."""
    return normalize_dashboard_order(load().get("dashboard_order"))


def set_dashboard_order(order) -> list[str]:
    """Persiste un ordre validé et le retourne."""
    value = normalize_dashboard_order(order)
    data = load()
    data["dashboard_order"] = value
    save(data)
    return value


def reset_dashboard_order() -> list[str]:
    """Rétablit l'ordre d'origine des cartes."""
    return set_dashboard_order(list(DASHBOARD_CARD_IDS))


def move_dashboard_card(card_id: str, delta: int) -> list[str]:
    """Déplace une carte d'une position (+1 = descendre, -1 = monter)."""
    order = get_dashboard_order()
    key = str(card_id or "").strip().lower()
    try:
        index = order.index(key)
    except ValueError:
        return order
    target = max(0, min(len(order) - 1, index + int(delta)))
    if target == index:
        return order
    order.pop(index)
    order.insert(target, key)
    return set_dashboard_order(order)


def normalize_session_minutes(value) -> int:
    """30 / 60 / 90 ou 0 pour « personnalisé » ; 60 par défaut."""
    try:
        minutes = int(float(value))
    except (TypeError, ValueError):
        return 60
    if minutes in SESSION_PRESETS or minutes == 0:
        return minutes
    return 60


def normalize_custom_minutes(value) -> int:
    """Durée personnalisée bornée entre 1 et 1440 minutes."""
    try:
        minutes = int(float(value))
    except (TypeError, ValueError):
        return int(DEFAULTS["session_timer_custom"])
    return max(1, min(1440, minutes))


def get_session_timer() -> dict:
    """Réglage persistant complet du minuteur (aucune action automatique)."""
    data = load()
    minutes = normalize_session_minutes(data.get("session_timer_minutes"))
    custom = normalize_custom_minutes(data.get("session_timer_custom"))
    return {
        "enabled": bool(data.get("session_timer_enabled", False)),
        "minutes": minutes,
        "custom": custom,
        "effective_minutes": custom if minutes == 0 else minutes,
        "reminder": bool(data.get("session_timer_reminder", True)),
    }


def set_session_timer(
    enabled=None, minutes=None, custom=None, reminder=None
) -> dict:
    """Persiste les champs fournis du minuteur et retourne l'état complet."""
    data = load()
    current = get_session_timer()
    if enabled is not None:
        data["session_timer_enabled"] = bool(enabled)
    if minutes is not None:
        data["session_timer_minutes"] = normalize_session_minutes(minutes)
    if custom is not None:
        data["session_timer_custom"] = normalize_custom_minutes(custom)
    if reminder is not None:
        data["session_timer_reminder"] = bool(reminder)
    save(data)
    return get_session_timer()


def session_duration_seconds() -> int:
    """Durée effective du minuteur, en secondes."""
    return max(1, int(get_session_timer()["effective_minutes"]) * 60)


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


def save(data: dict, source: str = "application") -> None:
    """Persiste les réglages puis journalise les changements réels.

    ``source`` identifie l'origine du changement dans l'historique dédié. Une
    erreur d'historique ne doit jamais empêcher la sauvegarde des réglages.
    """
    previous = None
    try:
        config.ensure_app_dirs()
        if config.SETTINGS_FILE.exists():
            raw = json.loads(config.SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                previous = raw
        temporary = Path(str(config.SETTINGS_FILE) + ".tmp")
        temporary.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        temporary.replace(config.SETTINGS_FILE)
    except Exception as exc:
        log(f"Écriture préférences : {exc}", "WARNING")
        return
    if previous is None:
        return  # premier fichier : aucun état antérieur, donc aucun « changement »
    try:
        merged = dict(DEFAULTS)
        merged.update(previous)
        settings_history.record_snapshots(merged, data, source)
    except Exception as exc:
        log(f"Historique des réglages : {exc}", "WARNING")


def should_auto_clean() -> bool:
    data = load()
    return bool(data.get("auto_clean")) and data.get("last_auto_clean") != date.today().isoformat()


def mark_auto_clean_done() -> None:
    data = load()
    data["last_auto_clean"] = date.today().isoformat()
    save(data)
