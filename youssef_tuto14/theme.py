"""Thème centralisé The Golden Clean (Or / Clair, Or / Sombre, Bleu Nuit).

``apply_theme()`` est le seul point d'entrée : il met à jour CustomTkinter,
remplace *en place* le contenu de ``config.COLORS`` (tous les modules qui
l'ont importé partagent le même dictionnaire) et notifie les listeners.

L'interface principale se reconstruit après notification : les canvas sont
donc recréés avec la bonne palette, sans toucher à ``modernui.PAINT_PAUSED``
ni au rafraîchissement périodique des jauges.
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
PALETTES = {
    "Light": LIGHT_PALETTE,
    "Dark": DARK_PALETTE,
    "Night": NIGHT_PALETTE,
}

# CustomTkinter ne connaît que light/dark/system : "Bleu Nuit" est une palette
# sombre, donc on demande le mode sombre à CTk et on garde "Night" côté TGC.
CTK_MODES = {"Light": "light", "Dark": "dark", "Night": "dark"}

_listeners: list = []


def register_listener(callback) -> None:
    """Enregistre une fonction appelée avec le nouveau mode après bascule."""
    if callback not in _listeners:
        _listeners.append(callback)


def current_mode() -> str:
    """Mode actuellement persisté dans settings.json."""
    return settings.get_appearance()


def apply_theme(mode: str | None = None, persist: bool = False) -> str:
    """Applique un thème et retourne le mode normalisé.

    Modes possibles : ``Light`` (Or / Clair), ``Dark`` (Or / Sombre),
    ``Night`` (Bleu Nuit). ``persist=True`` enregistre le choix dans
    settings.json ; c'est le cas uniquement lorsque l'utilisateur change
    l'apparence depuis l'interface.
    """
    target = settings.normalize_appearance(mode if mode is not None else current_mode())
    ctk.set_appearance_mode(CTK_MODES[target])
    config.APPEARANCE = target
    config.COLORS.clear()
    config.COLORS.update(PALETTES[target])
    if persist:
        settings.set_appearance(target)
        log(f"Apparence : {target} enregistrée.")
    for callback in list(_listeners):
        try:
            callback(target)
        except Exception as exc:
            log(f"Notification de thème : {exc}", "WARNING")
    return target
