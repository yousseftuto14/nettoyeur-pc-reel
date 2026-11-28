"""Mises à jour à distance via GitHub Releases.

L'application reste locale : ce module ne fait que lire la dernière release
publique et télécharger l'installateur. Rien n'est installé sans accord.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import re
import urllib.request
from pathlib import Path

from . import config
from .utils import log

UPDATE_DIR = config.APP_DATA / "updates"
USER_AGENT = "YoussefTuto14-Updater/4.1"


def _version_key(raw: str) -> tuple:
    """Clé de comparaison semver : stable > bêta pour un même tronc x.y.z."""
    value = raw.strip()
    if value.startswith("v"):
        value = value[1:]
    value = value.split("+", 1)[0]
    parts = value.split("-", 1)
    core = [int(n) for n in re.findall(r"\d+", parts[0])][:3]
    while len(core) < 3:
        core.append(0)
    if len(parts) == 1:
        # 1 = stable, 0 = pré-release : stable gagne à tronc égal.
        return core[0], core[1], core[2], 1, ()
    identifiers = tuple(
        (0, int(token)) if token.isdigit() else (1, token)
        for token in parts[1].split(".") if token
    )
    return core[0], core[1], core[2], 0, identifiers


def check_latest(repo: str | None = None) -> dict | None:
    """Retourne la release la plus récente si elle est plus nouvelle que la locale."""
    repo = repo or config.GITHUB_REPO
    if not repo or repo.startswith("TON_PSEUDO"):
        return None
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        log(f"Mise à jour : impossible de contacter GitHub ({exc})")
        return None

    tag = str(data.get("tag_name") or "")
    if _version_key(tag) <= _version_key(config.VERSION):
        return None

    asset = None
    for candidate in data.get("assets") or []:
        name = str(candidate.get("name") or "").lower()
        if name.endswith(".exe"):
            asset = candidate
            break
    if not asset:
        return None

    digest = str(asset.get("digest") or "")
    sha256 = digest.split(":", 1)[1] if ":" in digest else digest
    return {
        "version": tag.lstrip("v"),
        "notes": str(data.get("body") or ""),
        "name": str(asset.get("name") or "Installateur Youssef Tuto14.exe"),
        "url": str(asset.get("browser_download_url") or ""),
        "sha256": sha256.lower(),
        "html_url": str(data.get("html_url") or url),
    }


def download_release(release: dict) -> Path:
    """Télécharge et vérifie l'installateur (SHA-256 si fourni par GitHub)."""
    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    target = UPDATE_DIR / release["name"]
    request = urllib.request.Request(release["url"], headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    with urllib.request.urlopen(request, timeout=180) as response, target.open("wb") as out:
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            out.write(chunk)
            digest.update(chunk)
    if release.get("sha256") and digest.hexdigest().lower() != release["sha256"]:
        target.unlink(missing_ok=True)
        raise ValueError("Signature SHA-256 invalide : installation refusée.")
    log(f"Mise à jour téléchargée et vérifiée : {target}")
    return target


def launch_installer(installer: Path) -> bool:
    """Lance l'installateur avec élévation UAC, en mode mise à jour silencieuse."""
    try:
        result = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            str(installer),
            "--silent --update",
            str(installer.parent),
            1,
        )
        return int(result) > 32
    except Exception as exc:
        log(f"Mise à jour : lancement impossible ({exc})")
        return False
