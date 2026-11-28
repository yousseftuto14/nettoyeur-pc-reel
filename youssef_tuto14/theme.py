"""Thème centralisé The Golden Clean (Or / Clair, Or / Sombre, Bleu Nuit, Custom).

``apply_theme()`` est le seul point d'entrée : il met à jour CustomTkinter,
remplace *en place* le contenu de ``config.COLORS`` (tous les modules qui
l'ont importé partagent le même dictionnaire) et notifie les listeners.

L'interface principale se reconstruit après notification : les canvas sont
donc recréés avec la bonne palette, sans toucher à ``modernui.PAINT_PAUSED``
ni au rafraîchissement périodique des jauges. Le mode faible encre aplatit
la palette choisie sans toucher aux palettes d'origine. Le 4e mode « Custom »
utilise trois couleurs strictement validées (#RRGGBB) et garde des couleurs
sémantiques sûres (danger, succès, information) dérivées des palettes stables.
La taille des polices est centralisée dans ``scaled_font()`` (1.0 / 1.15 / 1.30).
"""

from __future__ import annotations

import customtkinter as ctk

from . import config, settings
from .utils import log

# Copies figées des palettes : servent de source de vérité même après
# plusieurs bascules (config.COLORS est, lui, modifié en place).
LIGHT_PALETTE = dict(config.COLORS)
DARK_PALETTE = dict(config.DARK_COLORS)
NIGHT_PALETTE = dict(config.NIGHT_COLORS)

# Dictionnaire muté en place à chaque lecture du mode Custom : PALETTES garde
# toujours la même référence, même après un changement de couleurs.
CUSTOM_PALETTE = dict(LIGHT_PALETTE)
PALETTES = {
    "Light": LIGHT_PALETTE,
    "Dark": DARK_PALETTE,
    "Night": NIGHT_PALETTE,
    "Custom": CUSTOM_PALETTE,
}

# CustomTkinter ne connaît que light/dark/system : "Bleu Nuit" et les fonds
# sombres personnalisés demandent le mode sombre à CTk, tout en gardant le
# nom TGC côté application.
CTK_MODES = {"Light": "light", "Dark": "dark", "Night": "dark", "Custom": "light"}

_listeners: list = []


def register_listener(callback) -> None:
    """Enregistre une fonction appelée avec le nouveau mode après bascule."""
    if callback not in _listeners:
        _listeners.append(callback)


def current_mode() -> str:
    """Mode actuellement persisté dans settings.json."""
    return settings.get_appearance()


def is_low_ink() -> bool:
    """Le rendu plat (faible encre) est-il persistant ?"""
    return settings.get_low_ink()


def font_scale() -> float:
    """Facteur de taille des polices persistant (1.0 / 1.15 / 1.30)."""
    return settings.get_font_scale()


def scaled_font(base) -> tuple:
    """Retourne une police mise à l'échelle sans jamais modifier ``base``.

    Accepte un tuple ``(famille, taille, *styles)`` ou une taille seule.
    Les styles (gras, italique) et la famille sont conservés ; la taille est
    arrondie au pixel près avec un plancher de 8 px pour rester lisible.
    """
    if isinstance(base, (tuple, list)) and len(base) >= 2:
        family, size, *styles = base
    elif isinstance(base, (int, float)):
        family, size, styles = "Segoe UI", base, []
    else:
        return base
    try:
        size = int(round(float(size) * font_scale()))
    except (TypeError, ValueError):
        return base
    return (str(family), max(8, size), *styles)


# ---------------------------------------------------------------------------
# Palette personnalisée (4e mode) — couleurs validées par settings.py.
# ---------------------------------------------------------------------------
def _channels(color: str) -> tuple[int, int, int]:
    value = str(color or "").lstrip("#")
    try:
        return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except (ValueError, IndexError):
        return (0, 0, 0)


def _mix(first: str, second: str, strength: float) -> str:
    """Mélange deux couleurs hexadécimales (strength = part de ``second``)."""
    amount = max(0.0, min(1.0, strength))
    left, right = _channels(first), _channels(second)
    return "#" + "".join(
        f"{int(round(a * (1 - amount) + b * amount)):02X}"
        for a, b in zip(left, right)
    )


def _brightness(color: str) -> float:
    red, green, blue = _channels(color)
    return (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0


def refresh_custom_palette() -> dict:
    """Recalcule la palette Custom depuis settings.json et la retourne."""
    custom = settings.get_custom_colors()
    accent = custom["custom_accent"]
    bg = custom["custom_bg"]
    text = custom["custom_text"]
    dark = _brightness(bg) < 0.45
    base = dict(DARK_PALETTE if dark else LIGHT_PALETTE)
    # Sur fond sombre on éclaircit l'accent au survol, sur fond clair on
    # l'assombrit : le contraste reste suffisant dans les deux cas.
    hover = _mix(accent, "#FFFFFF" if dark else "#000000", 0.18)
    base.update(
        {
            "accent": accent,
            "accent_hover": hover,
            "bg": bg,
            "panel": _mix(bg, text, 0.06),
            "panel_light": _mix(bg, text, 0.13),
            "border": _mix(bg, text, 0.26),
            "text": text,
            "text_muted": _mix(text, bg, 0.38),
        }
    )
    CUSTOM_PALETTE.clear()
    CUSTOM_PALETTE.update(base)
    CTK_MODES["Custom"] = "dark" if dark else "light"
    return CUSTOM_PALETTE


def palette_for(mode: str | None = None) -> dict:
    """Copie de la palette demandée, aplatie si le mode faible encre est actif.

    Les palettes d'origine restent intactes : les fonds sont unifiés, les
    surfaces n'ont plus de teinte intermédiaire et les couleurs de survol
    deviennent identiques à la couleur de base. Aucun comportement
    applicatif n'est touché.
    """
    target = settings.normalize_appearance(mode if mode is not None else current_mode())
    if target == "Custom":
        refresh_custom_palette()
    colors = dict(PALETTES[target])
    if is_low_ink():
        colors["panel"] = colors["bg"]
        colors["panel_light"] = colors["bg"]
        colors["accent_hover"] = colors["accent"]
        colors["danger_hover"] = colors["danger"]
    return colors


def apply_theme(mode: str | None = None, persist: bool = False) -> str:
    """Applique un thème et retourne le mode normalisé.

    Modes possibles : ``Light`` (Or / Clair), ``Dark`` (Or / Sombre),
    ``Night`` (Bleu Nuit), ``Custom`` (3 couleurs choisies dans À propos).
    ``persist=True`` enregistre le choix dans settings.json ; c'est le cas
    uniquement lorsque l'utilisateur change l'apparence depuis l'interface.
    """
    target = settings.normalize_appearance(mode if mode is not None else current_mode())
    ctk.set_appearance_mode(CTK_MODES[target])
    config.APPEARANCE = target
    config.COLORS.clear()
    config.COLORS.update(palette_for(target))
    if persist:
        settings.set_appearance(target)
        log(f"Apparence : {target} enregistrée.")
    for callback in list(_listeners):
        try:
            callback(target)
        except Exception as exc:
            log(f"Notification de thème : {exc}", "WARNING")
    return target
