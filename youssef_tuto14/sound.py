"""Sons discrets de fin d'opération (stdlib Windows uniquement).

Aucun fichier audio embarqué : ``winsound.MessageBeep`` produit un son court
fourni par Windows. Le réglage persistant ``sound_enabled`` est vérifié à
chaque appel : un son ne joue jamais pendant une opération lorsque l'utilisateur
l'a désactivé. Le mode performance (rendu allégé) coupe également les sons.
Aucun réseau, aucune télémétrie, aucune dépendance tierce.
"""

from __future__ import annotations

from . import settings
from .utils import log

try:  # winsound n'existe pas hors Windows : repli silencieux et honnête.
    import winsound
except ImportError:  # pragma: no cover - environnement non Windows
    winsound = None  # type: ignore[assignment]

SOUND_CLEAN = "clean"
SOUND_SCAN = "scan"
SOUND_UPDATE = "update"

# Signaux Windows courts et distincts, sans ressource externe.
_BEEP_KINDS = {
    SOUND_CLEAN: "MB_ICONASTERISK",
    SOUND_SCAN: "MB_ICONINFORMATION",
    SOUND_UPDATE: "MB_ICONEXCLAMATION",
}


def available() -> bool:
    """Vrai si le module winsound est utilisable sur cet OS."""
    return winsound is not None


def play(kind: str, performance_mode: bool = False) -> bool:
    """Joue un son court si le réglage et le mode le permettent.

    Retourne ``True`` uniquement lorsqu'un son a réellement été déclenché.
    Aucune exception ne doit jamais interrompre un nettoyage ou un scan.
    """
    if not settings.get_sound_enabled() or performance_mode:
        return False
    signal = _BEEP_KINDS.get(str(kind or ""))
    if signal is None or winsound is None:
        return False
    try:
        winsound.MessageBeep(getattr(winsound, signal))
        return True
    except Exception as exc:
        log(f"Son indisponible ({kind}) : {exc}", "WARNING")
        return False
