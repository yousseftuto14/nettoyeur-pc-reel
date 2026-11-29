"""Bouton d'arrêt d'urgence (5.9.0).

Registre central des callbacks d'arrêt enregistrés par l'interface. Le bouton
appelle ``stop_all()`` : chaque opération annulable reçoit l'ordre d'arrêt, les
exceptions sont isolées et journalisées, et l'état reste cohérent. Aucun thread
n'est tué brutalement : les workers reçoivent un événement d'annulation et
terminent proprement. Les suppressions déjà appliquées sont signalées
explicitement par le moteur de nettoyage, sans prétendre les annuler.
"""

from __future__ import annotations

import threading

from .utils import log

MAX_CALLBACKS = 32


class EmergencyController:
    """Registre borné de callbacks d'arrêt, thread-safe."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._callbacks: dict[str, object] = {}
        self.stop_count = 0
        self.last_results: dict[str, bool] = {}

    def register(self, name: str, callback) -> None:
        """Enregistre un arrêt idempotent (remplace un ancien callback homonyme)."""
        key = str(name or "").strip()
        if not key or not callable(callback):
            raise ValueError("Callback d'arrêt invalide.")
        with self._lock:
            if key not in self._callbacks and len(self._callbacks) >= MAX_CALLBACKS:
                raise ValueError("Registre d'arrêt d'urgence plein.")
            self._callbacks[key] = callback

    def unregister(self, name: str) -> None:
        with self._lock:
            self._callbacks.pop(str(name or ""), None)

    def stop_all(self) -> dict[str, bool]:
        """Appelle tous les arrêts enregistrés ; retourne leur résultat réel."""
        with self._lock:
            callbacks = list(self._callbacks.items())
        results: dict[str, bool] = {}
        for name, callback in callbacks:
            try:
                callback()
                results[name] = True
            except Exception as exc:
                results[name] = False
                log(f"Arrêt d'urgence : échec de l'arrêt {name} ({exc})", "WARNING")
        self.stop_count += 1
        self.last_results = results
        log(
            f"Arrêt d'urgence : {sum(1 for ok in results.values() if ok)}/{len(results)} "
            "arrêts exécutés — aucun thread forcé.",
            "WARNING",
        )
        return results
