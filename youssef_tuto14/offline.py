"""Mode hors ligne forcé (5.9.0).

Quand ``offline_mode`` est actif, aucun appel réseau automatique ne doit partir :
updater au démarrage, comparateur de versions, assistant de mise à jour et
Console Dev sont bloqués AVANT toute création de requête. Une action explicitement
demandée par l'utilisateur peut passer avec ``explicit=True`` ; l'interface doit
alors afficher un avertissement clair avant l'appel.

Ce module ne fait aucune requête lui-même : c'est un point de contrôle central,
testable avec un mock qui compte les appels ``urllib``.
"""

from __future__ import annotations

from . import settings
from .utils import log

BLOCK_MESSAGE = (
    "Mode hors ligne actif : aucun appel réseau automatique n'a été effectué. "
    "Désactive le mode hors ligne dans À propos pour autoriser les vérifications."
)
WARNING_MESSAGE = (
    "Mode hors ligne actif : vérification réseau explicitement demandée. "
    "Seules les données publiques de release seront lues (aucune télémétrie)."
)


class OfflineModeError(RuntimeError):
    """Levée quand une opération réseau est refusée par le mode hors ligne."""


def is_enabled() -> bool:
    """État persistant réel du mode hors ligne."""
    return settings.get_offline_mode()


def guard(source: str, *, explicit: bool = False) -> bool:
    """Autorise ou refuse un appel réseau ; journalise tout refus.

    ``source`` identifie l'appelant dans le journal local. Retourne ``True``
    quand l'appel peut continuer.
    """
    if not is_enabled():
        return True
    if explicit:
        log(f"Mode hors ligne : {source} explicitement demandé — avertissement affiché.", "WARNING")
        return True
    log(f"Mode hors ligne : {source} bloqué avant tout appel réseau.", "WARNING")
    return False


def require(source: str, *, explicit: bool = False) -> None:
    """Variante levante de :func:`guard`, pour les fonctions qui lèvent déjà."""
    if not guard(source, explicit=explicit):
        raise OfflineModeError(BLOCK_MESSAGE)
