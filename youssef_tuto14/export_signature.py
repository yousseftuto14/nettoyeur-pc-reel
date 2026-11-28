"""Signature locale HMAC-SHA256 des exports de préférences.

La clé est générée sur ce PC, stockée uniquement dans
``%APPDATA%\\The Golden Clean\\export_key.bin`` et n'est jamais affichée,
journalisée ni incluse dans un export ou une synchronisation LAN. Elle sert à
détecter une modification d'un fichier d'export après sa création, pas à
chiffrer son contenu.

API :
    sign_payload(payload) -> wrapped
    verify_wrapped(wrapped) -> (ok, payload, reason)

Les exports anciens (non enveloppés) restent lisibles : ``verify_wrapped``
renvoie ``ok=False`` avec ``REASON_MISSING`` et le payload d'origine, afin que
l'interface puisse demander une confirmation explicite avant import.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
from pathlib import Path

from . import config
from .utils import log

ALGORITHM = "HMAC-SHA256"
KEY_FILE: Path = config.APP_DATA / "export_key.bin"
KEY_BYTES = 32
_HEX_SIGNATURE = re.compile(r"^[0-9a-fA-F]{64}$")

REASON_OK = "signature valide"
REASON_MISSING = "signature absente (ancien export ou fichier modifié)"
REASON_INVALID = "signature invalide (export modifié ou clé différente)"
REASON_UNSUPPORTED = "algorithme de signature non pris en charge"
REASON_MALFORMED = "structure d'export signé invalide"
REASON_KEY_UNAVAILABLE = "clé de signature locale indisponible"


def _canonical(payload: dict) -> bytes:
    """Sérialisation déterministe : la même charge utile donne la même signature."""
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _restrict_permissions(path: Path) -> None:
    """Meilleur effort sur Windows : retirer l'héritage ACL et garder l'utilisateur."""
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    if os.name != "nt":
        return
    try:
        identity = subprocess.run(
            ["whoami"], capture_output=True, text=True, timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
        if not identity:
            return
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{identity}:(F)"],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        # Restriction ACL au mieux : la clé reste de toute façon hors de tout export.
        pass


def ensure_key() -> bytes:
    """Retourne la clé locale, en la créant si besoin (jamais journalisée)."""
    if KEY_FILE.is_file():
        try:
            data = KEY_FILE.read_bytes()
            if len(data) == KEY_BYTES:
                return data
            log("Signature : clé locale invalide, régénération.", "WARNING")
        except OSError as exc:
            log(f"Signature : lecture de la clé impossible ({exc})", "WARNING")
    config.ensure_app_dirs()
    data = secrets.token_bytes(KEY_BYTES)
    temporary = Path(str(KEY_FILE) + ".tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    _restrict_permissions(temporary)
    temporary.replace(KEY_FILE)
    _restrict_permissions(KEY_FILE)
    log("Signature : clé locale générée (%APPDATA%\\The Golden Clean\\export_key.bin).")
    return data


def sign_payload(payload: dict) -> dict:
    """Enveloppe ``payload`` avec son HMAC-SHA256 calculé localement."""
    if not isinstance(payload, dict):
        raise ValueError("La charge utile d'un export doit être un objet JSON.")
    signature = hmac.new(ensure_key(), _canonical(payload), hashlib.sha256).hexdigest()
    return {
        "algorithm": ALGORITHM,
        "signature": signature,
        "payload": payload,
    }


def verify_wrapped(wrapped) -> tuple[bool, dict | None, str]:
    """Vérifie une enveloppe signée.

    Retourne ``(ok, payload, reason)``. Même en cas d'échec, ``payload`` est
    renvoyé dès qu'il est lisible : l'interface peut ainsi proposer un import
    manuel explicite pour les anciens exports non signés.
    """
    if not isinstance(wrapped, dict):
        return False, None, REASON_MALFORMED
    looks_wrapped = any(
        key in wrapped for key in ("algorithm", "signature", "payload")
    )
    if not looks_wrapped:
        return False, wrapped, REASON_MISSING  # export antérieur à la signature
    payload = wrapped.get("payload")
    if not isinstance(payload, dict):
        return False, None, REASON_MALFORMED
    if wrapped.get("algorithm") != ALGORITHM:
        return False, payload, REASON_UNSUPPORTED
    signature = wrapped.get("signature")
    if not isinstance(signature, str) or not signature.strip():
        return False, payload, REASON_MISSING
    if not _HEX_SIGNATURE.fullmatch(signature.strip()):
        return False, payload, REASON_INVALID
    try:
        key = ensure_key()
    except Exception as exc:
        log(f"Signature : clé indisponible ({exc})", "WARNING")
        return False, payload, REASON_KEY_UNAVAILABLE
    expected = hmac.new(key, _canonical(payload), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.strip().lower()):
        return False, payload, REASON_INVALID
    return True, payload, REASON_OK


def inspect(wrapped) -> tuple[dict | None, dict]:
    """Extrait le payload et décrit l'état de la signature (sans clé affichée)."""
    ok, payload, reason = verify_wrapped(wrapped)
    is_wrapped = isinstance(wrapped, dict) and "payload" in wrapped
    return payload, {
        "wrapped": is_wrapped,
        "valid": bool(ok),
        "reason": reason,
    }
