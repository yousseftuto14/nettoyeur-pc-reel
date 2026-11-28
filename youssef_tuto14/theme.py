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
Le contraste renforcé (5.3.0) utilise une palette dédiée par mode, cumulable
avec faible encre et performance, sans changer les comportements applicatifs.
"""

from __future__ import annotations

import customtkinter as ctk

from . import config, settings
from .utils import log

# Pillow reste OPTIONNEL : l'import ne doit jamais casser le build ni l'app.
try:  # pragma: no cover - dépend de l'environnement
    from PIL import Image, ImageStat  # type: ignore[import-not-found]
except Exception:  # Pillow absent : repli Tk / aucun calcul
    Image = None  # type: ignore[assignment]
    ImageStat = None  # type: ignore[assignment]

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

# ---------------------------------------------------------------------------
# Contraste renforcé : une palette dédiée par mode, jamais une simple opacity.
# Fonds quasi purs, texte/bordures extremes et couleurs sémantiques saturées.
# Le mode Custom conserve les couleurs choisies mais force des oppositions lisibles.
# ---------------------------------------------------------------------------
LIGHT_HC_PALETTE = dict(LIGHT_PALETTE)
LIGHT_HC_PALETTE.update(
    {
        "accent": "#6B4A00", "accent_hover": "#4A3200",
        "green": "#005E3D", "purple": "#5A3A00", "pink": "#8A2E00",
        "orange": "#7A4E00", "danger": "#A00000", "danger_hover": "#7A0000",
        "warning": "#7A4E00", "info": "#004E8C",
        "bg": "#FFFFFF", "panel": "#FFFFFF", "panel_light": "#EFEFEF",
        "border": "#000000", "text": "#000000", "text_muted": "#2E2E2E",
    }
)
DARK_HC_PALETTE = dict(DARK_PALETTE)
DARK_HC_PALETTE.update(
    {
        "accent": "#FFD400", "accent_hover": "#FFF07A",
        "green": "#55FFB0", "purple": "#FFD400", "pink": "#FFB08A",
        "orange": "#FFB300", "danger": "#FF6B6B", "danger_hover": "#FF9090",
        "warning": "#FFB300", "info": "#9CCBFF",
        "bg": "#000000", "panel": "#080808", "panel_light": "#181818",
        "border": "#FFFFFF", "text": "#FFFFFF", "text_muted": "#E6E6E6",
    }
)
NIGHT_HC_PALETTE = dict(NIGHT_PALETTE)
NIGHT_HC_PALETTE.update(
    {
        "accent": "#FFD400", "accent_hover": "#FFF07A",
        "green": "#55FFB0", "purple": "#FFD400", "pink": "#FFB08A",
        "orange": "#FFB300", "danger": "#FF6B6B", "danger_hover": "#FF9090",
        "warning": "#FFB300", "info": "#A8D8FF",
        "bg": "#00060F", "panel": "#071122", "panel_light": "#10203A",
        "border": "#FFFFFF", "text": "#FFFFFF", "text_muted": "#E4EEFF",
    }
)
CUSTOM_HC_PALETTE = dict(LIGHT_HC_PALETTE)

HC_PALETTES = {
    "Light": LIGHT_HC_PALETTE,
    "Dark": DARK_HC_PALETTE,
    "Night": NIGHT_HC_PALETTE,
    "Custom": CUSTOM_HC_PALETTE,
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


def is_high_contrast() -> bool:
    """Le contraste renforcé est-il persistant ?"""
    return settings.get_high_contrast()


def apply_high_contrast(enabled: bool, persist: bool = True) -> bool:
    """Active le contraste renforcé puis réapplique le thème courant.

    La notification aux listeners est identique à celle d'un changement
    d'apparence : l'interface respecte donc les mêmes gardes et la
    reconstruction différée pendant un nettoyage ou un scan.
    """
    value = settings.set_high_contrast(enabled) if persist else bool(enabled)
    # Même avec persist=False (aperçu / smoke), la palette doit réellement
    # basculer : on transmet l'état voulu à apply_theme.
    apply_theme(persist=False, high_contrast=value)
    log(f"Contraste renforcé : {'activé' if value else 'désactivé'}.")
    return value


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
    # Palette Custom à contraste renforcé : les trois couleurs choisies restent
    # la source, mais le texte et les bordures deviennent des oppositions fortes.
    semantic = dict(DARK_HC_PALETTE if dark else LIGHT_HC_PALETTE)
    strong_text = "#FFFFFF" if dark else "#000000"
    custom_hc = dict(semantic)
    custom_hc.update(
        {
            "accent": _mix(accent, strong_text, 0.15),
            "accent_hover": accent,
            "bg": bg,
            "panel": bg,
            "panel_light": _mix(bg, strong_text, 0.10),
            "border": strong_text,
            "text": strong_text,
            "text_muted": _mix(strong_text, bg, 0.15),
        }
    )
    CUSTOM_HC_PALETTE.clear()
    CUSTOM_HC_PALETTE.update(custom_hc)
    CTK_MODES["Custom"] = "dark" if dark else "light"
    return CUSTOM_PALETTE


def palette_for(mode: str | None = None, high_contrast: bool | None = None) -> dict:
    """Copie de la palette demandée, aplatie si le mode faible encre est actif.

    Les palettes d'origine restent intactes : les fonds sont unifiés, les
    surfaces n'ont plus de teinte intermédiaire et les couleurs de survol
    deviennent identiques à la couleur de base. Aucun comportement
    applicatif n'est touché.
    """
    target = settings.normalize_appearance(mode if mode is not None else current_mode())
    if target == "Custom":
        refresh_custom_palette()
    use_hc = is_high_contrast() if high_contrast is None else bool(high_contrast)
    colors = dict(HC_PALETTES[target] if use_hc else PALETTES[target])
    if is_low_ink():
        colors["panel"] = colors["bg"]
        colors["panel_light"] = colors["bg"]
        colors["accent_hover"] = colors["accent"]
        colors["danger_hover"] = colors["danger"]
    return colors


def apply_theme(
    mode: str | None = None, persist: bool = False, high_contrast: bool | None = None
) -> str:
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
    config.COLORS.update(palette_for(target, high_contrast))
    if persist:
        settings.set_appearance(target)
        log(f"Apparence : {target} enregistrée.")
    for callback in list(_listeners):
        try:
            callback(target)
        except Exception as exc:
            log(f"Notification de thème : {exc}", "WARNING")
    return target


# ---------------------------------------------------------------------------
# 5.6.0 — fond photo : luminance moyenne et contraste automatique du texte.
# ---------------------------------------------------------------------------
def image_luminance(path, master=None) -> float | None:
    """Luminance moyenne 0.0 (noir) à 1.0 (blanc), ou ``None`` si illisible.

    Pillow est utilisé quand il est installé (lecture en flux + vignette 32×32,
    jamais l'image complète en mémoire graphique). Sans Pillow, Tkinter/PhotoImage
    tente la lecture ; les formats non pris en charge (JPEG selon la version de
    Tk) retournent ``None`` sans jamais faire échouer l'interface.
    """
    try:
        if Image is not None and ImageStat is not None:
            with Image.open(str(path)) as source:
                source = source.convert("RGB")
                source.thumbnail((32, 32))
                red, green, blue = ImageStat.Stat(source).mean[:3]
            value = (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0
            return max(0.0, min(1.0, float(value)))
        if master is None:
            return None
        import tkinter as tk

        picture = tk.PhotoImage(file=str(path), master=master)
        width, height = picture.width(), picture.height()
        samples = 0
        total = 0.0
        step_x = max(1, width // 16)
        step_y = max(1, height // 16)
        for x in range(0, width, step_x):
            for y in range(0, height, step_y):
                pixel = str(picture.get(x, y)).lstrip("#")
                if len(pixel) < 6:
                    continue
                red = int(pixel[0:2], 16)
                green = int(pixel[2:4], 16)
                blue = int(pixel[4:6], 16)
                total += (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0
                samples += 1
        return max(0.0, min(1.0, total / samples)) if samples else None
    except Exception as exc:
        log(f"Luminance image indisponible : {exc}", "WARNING")
        return None


def photo_text_color(path, master=None) -> str:
    """Couleur de texte lisible sur le fond photo, ou ``""`` si non calculable."""
    luminance = image_luminance(path, master)
    if luminance is None:
        return ""
    return "#171208" if luminance >= 0.5 else "#FFF6DF"
