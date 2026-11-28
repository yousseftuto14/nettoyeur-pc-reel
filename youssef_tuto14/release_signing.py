"""Signature GPG des releases — opération MANUELLE, jamais automatique.

Le module ne génère aucune clé et ne manipule aucun secret : il détecte
GnuPG, utilise un homedir de signature dédié dans %APPDATA%, et signe un asset
avec l'empreinte publique configurée dans ``config.GPG_FINGERPRINT``.

La vérification automatique de l'application reste taille + SHA-256. Une
vérification GPG complète demande GnuPG côté utilisateur ; c'est dit clairement
dans l'interface. Aucune dépendance externe n'est ajoutée.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from . import config
from .utils import log

SIGN_TIMEOUT_SECONDS = 180
EXPORT_TIMEOUT_SECONDS = 30
SIGNED_SUFFIXES = (".exe", ".apk", ".msi", ".zip")


def gpg_executable() -> Path | None:
    """Trouve gpg.exe sans chemin codé en dur pour une machine donnée.

    Ordre : PATH, puis emplacement standard de Git for Windows (variable
    ``ProgramFiles``), puis ``Program Files (x86)``. Retourne ``None`` si GnuPG
    est absent : l'interface affiche alors un état explicite.
    """
    candidates: list[Path] = []
    for name in ("gpg", "gpg.exe"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    for root in (program_files, program_files_x86):
        candidates.append(Path(root) / "Git" / "usr" / "bin" / "gpg.exe")
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def is_available() -> bool:
    """GnuPG est-il détectable sur cette machine ?"""
    return gpg_executable() is not None


def signing_home() -> Path:
    """Homedir GnuPG dédié à la signature des releases (jamais le homedir personnel)."""
    return Path(config.GPG_SIGNING_HOME)


def fingerprint() -> str:
    """Empreinte PUBLIQUE configurée pour les releases stables."""
    return config.GPG_FINGERPRINT


def public_key_armored() -> str:
    """Clé publique au format armor, si elle est déjà importée dans le homedir.

    Retourne une chaîne vide si GnuPG est absent ou si la clé n'est pas locale :
    la clé publique est de toute façon publiée comme asset de release.
    """
    executable = gpg_executable()
    home = signing_home()
    if executable is None or not home.is_dir():
        return ""
    command = [
        str(executable), "--homedir", str(home), "--batch", "--no-tty",
        "--armor", "--export", fingerprint(),
    ]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=EXPORT_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"Export clé publique GPG impossible : {exc}", "WARNING")
        return ""
    if result.returncode != 0:
        log(f"Export clé publique GPG : code {result.returncode}.", "WARNING")
        return ""
    return str(result.stdout or "").strip()


def sign_asset(path, overwrite: bool = False) -> Path:
    """Crée la signature détachée ``<asset>.asc`` et retourne son chemin.

    ``path`` doit être un asset de release réel et local. La clé privée doit
    déjà se trouver dans le homedir dédié : ce module ne la génère jamais.
    Aucun secret n'est affiché ni journalisé.
    """
    asset = Path(path).expanduser()
    if not asset.is_file() or asset.is_symlink():
        raise ValueError("Asset introuvable ou lien symbolique refusé.")
    if asset.suffix.lower() not in SIGNED_SUFFIXES:
        raise ValueError("Seuls .exe, .apk, .msi et .zip peuvent être signés.")
    if asset.stat().st_size == 0:
        raise ValueError("Asset vide : signature refusée.")
    signature = asset.with_name(asset.name + ".asc")
    if signature.exists() and not overwrite:
        raise FileExistsError(f"Signature déjà présente : {signature.name}")
    executable = gpg_executable()
    if executable is None:
        raise RuntimeError("GnuPG (gpg.exe) est introuvable sur cette machine.")
    home = signing_home()
    home.mkdir(parents=True, exist_ok=True)
    command = [
        str(executable), "--homedir", str(home), "--batch", "--yes", "--no-tty",
        "--local-user", fingerprint(), "--armor", "--detach-sign",
        "--output", str(signature), str(asset),
    ]
    try:
        result = subprocess.run(
            command, cwd=str(asset.parent), capture_output=True, text=True,
            timeout=SIGN_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Signature GPG impossible : {type(exc).__name__}") from None
    if result.returncode != 0 or not signature.is_file() or signature.stat().st_size == 0:
        detail = str(result.stderr or "").strip().splitlines()
        short = detail[-1][:160] if detail else f"code {result.returncode}"
        signature.unlink(missing_ok=True)
        raise RuntimeError(f"GnuPG a refusé la signature : {short}")
    log(f"Signature GPG créée : {signature.name} pour {asset.name}.")
    return signature


def verification_hint() -> str:
    """Commandes réelles de vérification, affichées telles quelles dans l'UI."""
    return (
        "gpg --keyserver keyserver.ubuntu.com --recv-keys " + fingerprint() + "\n"
        "gpg --verify <asset>.asc <asset>\n"
        f"Clé publique : {config.GPG_PUBLIC_KEY_URL}"
    )
