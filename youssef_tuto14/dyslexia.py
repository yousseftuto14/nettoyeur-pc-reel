"""Mode dyslexie — typographie lisible appliquée sans reconstruction d'interface.

Le réglage persistant ``dyslexia_mode`` est lu dans ``settings.json``. La
bascule agit directement sur les zones de texte à hauteur fixe et sur les
couleurs de texte : aucun changement de géométrie, aucun rebuild après
affichage, aucune altération des thèmes, du contraste élevé ou du RTL arabe.
Les libellés et boutons gardent leur police d'origine : leurs métriques
différeraient et décaleraient tous les widgets suivants.

Limite honnête : Tkinter n'expose pas l'espacement des caractères. L'écartement
est obtenu par une police monospace large (Consolas si présente, sinon
Segoe UI) et l'espacement des lignes par ``spacing1``/``spacing3`` des zones
de texte. Le contraste doux est désactivé quand le contraste élevé est actif.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

from . import config, settings
from .utils import log

_READING_CANDIDATES = ("Consolas", "Segoe UI", "Verdana", "Tahoma", "Arial")
_CODE_CANDIDATES = ("Consolas", "Lucida Console", "Courier New", "Segoe UI")
_LINE_SPACING = 4
_SOFTEN_STRENGTH = 0.12

_families_cache: tuple[str, ...] | None = None
_original_fonts: dict[str, tuple] = {}
_original_colors: dict[str, str] = {}


def enabled() -> bool:
    """État persistant du mode dyslexie."""
    return settings.get_dyslexia_mode()


def available_families() -> tuple[str, ...]:
    """Polices réellement installées sur cet OS (cache local, sans réseau)."""
    global _families_cache
    if _families_cache is not None:
        return _families_cache
    try:
        root = tk._default_root  # type: ignore[attr-defined]
        found = tuple(tkfont.families(root) if root is not None else tkfont.families())
        if found:  # sans racine Tk, ne pas figer un cache vide
            _families_cache = found
        return found
    except Exception:
        return ()


def _pick(candidates) -> str:
    available = {name.casefold() for name in available_families()}
    for candidate in candidates:
        if candidate.casefold() in available:
            return candidate
    return candidates[-1]


def reading_family() -> str:
    """Police lisible choisie parmi celles réellement disponibles."""
    return _pick(_READING_CANDIDATES)


def code_family() -> str:
    """Police monospace lisible pour les zones techniques."""
    return _pick(_CODE_CANDIDATES)


def _is_mono(family: str) -> bool:
    text = str(family or "").casefold()
    return any(word in text for word in ("mono", "consolas", "courier", "lucida"))


def map_font(font):
    """Remplace uniquement la famille d'une police, jamais sa taille."""
    if not enabled():
        return font
    if not isinstance(font, (tuple, list)) or len(font) < 2:
        return font
    family, size, *styles = font
    target = code_family() if _is_mono(family) else reading_family()
    return (target, size, *styles)


def _channels(color: str) -> tuple[int, int, int]:
    value = str(color or "").lstrip("#")
    try:
        return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
    except (ValueError, IndexError):
        return (0, 0, 0)


def soft_color(color: str) -> str:
    """Rapproche une couleur de texte du fond pour un contraste doux."""
    if settings.get_high_contrast() or not enabled():
        return color
    raw = str(color or "")
    if not raw.startswith("#") or len(raw) != 7:
        return raw
    background = _channels(config.COLORS.get("panel", "#FFFFFF"))
    foreground = _channels(raw)
    strength = max(0.0, min(1.0, _SOFTEN_STRENGTH))
    mixed = "#" + "".join(
        f"{int(round(first * (1 - strength) + second * strength)):02X}"
        for first, second in zip(foreground, background)
    )
    return mixed


def soft_palette() -> dict:
    """Copie de la palette active avec un contraste doux (thème préservé)."""
    if settings.get_high_contrast():
        return dict(config.COLORS)
    return {
        key: (soft_color(value) if key in ("text", "text_muted") else value)
        for key, value in config.COLORS.items()
    }


def clear() -> None:
    """Oublie les valeurs d'origine après une reconstruction des vues."""
    _original_fonts.clear()
    _original_colors.clear()


def apply_to(master, force: bool | None = None) -> dict:
    """Applique ou retire le mode sur les widgets existants, sans rebuild.

    Retourne un compteur factice utile aux diagnostics (polices, couleurs,
    zones de texte). Les widgets détruits entre deux appels sont ignorés.
    """
    wanted = enabled() if force is None else bool(force)
    stats = {"fonts": 0, "colors": 0, "spacing": 0}
    if not wanted:
        for widget_id, font in list(_original_fonts.items()):
            try:
                widget = master.nametowidget(widget_id)
                widget.configure(font=font)
                stats["fonts"] += 1
            except Exception:
                continue
        for widget_id, color in list(_original_colors.items()):
            try:
                widget = master.nametowidget(widget_id)
                widget.configure(text_color=color)
                stats["colors"] += 1
            except Exception:
                continue
        for widget in _walk(master):
            inner = getattr(widget, "_textbox", None)
            if inner is not None:
                try:
                    inner.configure(spacing1=0, spacing3=0)
                    stats["spacing"] += 1
                except Exception:
                    pass
        _original_fonts.clear()
        _original_colors.clear()
        return stats

    palette_map = {
        value: soft_color(value)
        for key, value in config.COLORS.items()
        if key in ("text", "text_muted", "accent", "green", "info", "warning")
    }
    for widget in _walk(master):
        widget_id = str(widget)
        inner = getattr(widget, "_textbox", None)
        # Seules les zones de texte ont une hauteur fixe : changer la police
        # d'un libellé ou d'un bouton décalerait tous les widgets suivants.
        if inner is not None:
            try:
                font = widget.cget("font")
            except Exception:
                font = None
            if isinstance(font, (tuple, list)) and len(font) >= 2:
                current = tuple(font)
                mapped = tuple(map_font(current))
                if current != mapped:
                    _original_fonts.setdefault(widget_id, current)
                    try:
                        widget.configure(font=mapped)
                        stats["fonts"] += 1
                    except Exception:
                        pass
        try:
            color = widget.cget("text_color")
        except Exception:
            color = None
        if isinstance(color, str) and color in palette_map and palette_map[color] != color:
            _original_colors.setdefault(widget_id, color)
            try:
                widget.configure(text_color=palette_map[color])
                stats["colors"] += 1
            except Exception:
                pass
        if inner is not None:
            try:
                inner.configure(spacing1=_LINE_SPACING, spacing3=_LINE_SPACING)
                stats["spacing"] += 1
            except Exception:
                pass
    if stats["fonts"] == 0 and stats["colors"] == 0:
        log("Mode dyslexie actif : police déjà lisible ou aucun widget à adapter.")
    return stats


def _walk(master):
    """Parcourt l'arbre Tk sans jamais le modifier pendant l'itération."""
    stack = [master]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(reversed(widget.winfo_children()))
        except Exception:
            continue
        yield widget
