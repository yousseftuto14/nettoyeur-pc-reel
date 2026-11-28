"""Minuteur de session entièrement local (5.4.0).

Aucune action automatique à la fin : une notification Windows locale est
envoyée dans un thread séparé et l'interface peut proposer « nettoyer
maintenant ». Aucune donnée n'est envoyée, aucun processus n'est fermé, aucun
nettoyage n'est lancé sans clic explicite de l'utilisateur.
"""

from __future__ import annotations

import threading
import time

from . import notifications, settings
from .utils import log


def format_remaining(seconds: float) -> str:
    """Format court MM:SS (ou HH:MM:SS au-delà d'une heure)."""
    value = max(0, int(seconds))
    hours, rest = divmod(value, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class SessionTimer:
    """Compte à rebours piloté par la boucle d'interface (pas de thread dédié)."""

    def __init__(self, on_trigger=None) -> None:
        self.on_trigger = on_trigger
        self.config = settings.get_session_timer()
        self.deadline = 0.0
        self.armed = False
        self.trigger_count = 0
        self.reload()

    def reload(self) -> None:
        """Recharge le réglage persistant et réarme le compte à rebours."""
        self.config = settings.get_session_timer()
        self.armed = bool(self.config["enabled"])
        self.deadline = time.monotonic() + settings.session_duration_seconds()
        return None

    def remaining(self, now: float | None = None) -> float:
        if not self.armed:
            return 0.0
        return max(0.0, self.deadline - (time.monotonic() if now is None else now))

    def label(self, now: float | None = None) -> str:
        """Libellé court affiché dans la barre latérale."""
        if not self.armed:
            return "SESSION —"
        return f"SESSION {format_remaining(self.remaining(now))}"

    def tick(self, now: float | None = None) -> bool:
        """Retourne True au moment du déclenchement (une seule fois)."""
        if not self.armed:
            return False
        current = time.monotonic() if now is None else now
        if current < self.deadline:
            return False
        self.armed = False
        self.trigger_count += 1
        minutes = self.config["effective_minutes"]
        log(
            f"Minuteur de session : fin après {minutes} min — notification locale, "
            "aucune action automatique."
        )

        def notify() -> None:
            notifications.notify(
                "The Golden Clean",
                f"Session de {minutes} min terminée. Aucune action automatique.",
            )

        threading.Thread(target=notify, daemon=True, name="TGC-SessionNotify").start()
        if callable(self.on_trigger):
            self.on_trigger(self.config)
        return True
