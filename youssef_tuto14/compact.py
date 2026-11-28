"""Mode compact — densité resserrée appliquée en place.

La bascule agit uniquement sur les boutons et les grands titres déjà créés :
hauteur minimale conservée (30 px), coins arrondis réduits, aucun widget
détruit, aucun conteneur déplacé, aucune reconstruction d'interface. Les
polices de lecture et les zones de texte ne sont pas modifiées, ce qui
préserve la compatibilité avec les 4 thèmes, FR/AR, le contraste élevé et le
mode dyslexie. Le réglage est persistant dans ``settings.json``.
"""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from . import settings
from .utils import log

MIN_BUTTON_HEIGHT = 30          # cible tactile/clavier conservée
MAX_UNCHANGED_HEIGHT = 34       # les petits boutons ne sont pas retouchés
MAX_CORNER_RADIUS = 8
MIN_TITLE_SIZE = 14

_ORIGINALS: dict[str, dict] = {}


def enabled() -> bool:
    """État persistant de la densité compacte."""
    return settings.get_compact_mode()


def clear() -> None:
    """Oublie les styles d'origine après une reconstruction des vues."""
    _ORIGINALS.clear()


def _walk(master):
    stack = [master]
    while stack:
        widget = stack.pop()
        try:
            children = widget.winfo_children()
        except Exception:
            continue
        for child in reversed(children):
            # Les Toplevel (assistant, widgets bureau) gardent leur densité.
            if isinstance(child, (tk.Toplevel, ctk.CTkToplevel)):
                continue
            stack.append(child)
        yield widget


def _compact_font(font):
    if not isinstance(font, (tuple, list)) or len(font) < 2:
        return None
    size = font[1]
    if not isinstance(size, (int, float)) or size < 16:
        return None
    return (font[0], max(MIN_TITLE_SIZE, int(size) - 2), *font[2:])


def apply_to(master, force: bool | None = None) -> dict:
    """Applique ou retire la densité sur les widgets existants.

    ``force=True`` active, ``force=False`` désactive, ``None`` lit le réglage
    persistant. Les valeurs d'origine sont mémorisées par identifiant Tk pour
    une restauration exacte, même après plusieurs bascules.
    """
    wanted = enabled() if force is None else bool(force)
    stats = {"buttons": 0, "titles": 0}
    if not wanted:
        for widget_id, original in list(_ORIGINALS.items()):
            try:
                widget = master.nametowidget(widget_id)
                if "height" in original:
                    widget.configure(height=original["height"])
                if "corner_radius" in original:
                    widget.configure(corner_radius=original["corner_radius"])
                if "font" in original:
                    widget.configure(font=original["font"])
                stats["buttons"] += 1
            except Exception:
                continue
        _ORIGINALS.clear()
        return stats

    for widget in _walk(master):
        widget_id = str(widget)
        original: dict = {}
        if isinstance(widget, ctk.CTkButton):
            try:
                height = int(widget.cget("height"))
                corner = int(widget.cget("corner_radius"))
            except (TypeError, ValueError):
                continue
            if height > MAX_UNCHANGED_HEIGHT:
                target = max(MIN_BUTTON_HEIGHT, round(height * 0.85))
                if target != height:
                    original["height"] = height
                    widget.configure(height=target)
                    stats["buttons"] += 1
            if corner > MAX_CORNER_RADIUS:
                original.setdefault("corner_radius", corner)
                widget.configure(corner_radius=MAX_CORNER_RADIUS)
        elif isinstance(widget, ctk.CTkLabel):
            try:
                font = widget.cget("font")
            except Exception:
                continue
            compacted = _compact_font(font)
            if compacted is not None and tuple(compacted) != tuple(font):
                original["font"] = tuple(font)
                widget.configure(font=compacted)
                stats["titles"] += 1
        if original:
            _ORIGINALS.setdefault(widget_id, {}).update(original)
    log(
        f"Mode compact {'activé' if wanted else 'désactivé'} : "
        f"{stats['buttons']} contrôle(s), {stats['titles']} titre(s).",
        "DEBUG",
    )
    return stats
