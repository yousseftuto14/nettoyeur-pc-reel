"""Mises à jour à distance via GitHub Releases.

L'application reste locale : ce module ne fait que lire la dernière release
publique et télécharger l'installateur. Rien n'est installé sans accord explicite.

Contrats de sécurité (5.6.0) : HTTPS uniquement, stable uniquement, taille et
SHA-256 OBLIGATOIRES, écriture atomique via ``.part``, nom d'asset assaini,
historique réel des téléchargements et lancement seulement si l'installateur
est enregistré ET vérifié.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from . import config, offline
from .utils import log

UPDATE_DIR = config.APP_DATA / "updates"
UPDATE_HISTORY_FILE = config.UPDATE_HISTORY_FILE
USER_AGENT = "TheGoldenClean-Updater/5.9"

API_TIMEOUT_SECONDS = 15
DOWNLOAD_TIMEOUT_SECONDS = 180
CHUNK_BYTES = 256 * 1024
MAX_UPDATE_BYTES = config.MAX_UPDATE_BYTES

STABLE_TAG_RE = re.compile(r"^v?\d+\.\d+\.\d+$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
ASSET_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _().-]*\.exe$", re.IGNORECASE)
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
ALLOWED_DOWNLOAD_HOSTS = {
    "github.com", "www.github.com", "objects.githubusercontent.com",
    "githubusercontent.com", "raw.githubusercontent.com",
}


def _version_key(raw: str) -> tuple:
    """Clé de comparaison semver : stable > bêta pour un même tronc x.y.z."""
    value = str(raw or "").strip()
    if value.startswith("v"):
        value = value[1:]
    value = value.split("+", 1)[0]
    parts = value.split("-", 1)
    numbers = [int(number) for number in re.findall(r"\d+", parts[0])][:3]
    while len(numbers) < 3:
        numbers.append(0)
    if len(parts) == 1:
        return numbers[0], numbers[1], numbers[2], 1, ()
    identifiers = tuple(
        (0, int(token)) if token.isdigit() else (1, token)
        for token in parts[1].split(".") if token
    )
    return numbers[0], numbers[1], numbers[2], 0, identifiers


def _allowed_https(url: str) -> bool:
    """Refuse toute URL qui n'est pas HTTPS sur un hôte GitHub connu."""
    from urllib.parse import urlsplit

    try:
        parts = urlsplit(str(url or ""))
    except ValueError:
        return False
    return (
        parts.scheme.lower() == "https"
        and bool(parts.netloc)
        and parts.hostname is not None
        and parts.hostname.lower() in ALLOWED_DOWNLOAD_HOSTS
    )


def _safe_asset_name(raw) -> str:
    """Nom de fichier local dérivé d'une donnée distante non fiable."""
    name = str(raw or "").strip()
    if not ASSET_NAME_RE.fullmatch(name) or len(name) > 160:
        raise ValueError(f"Nom d'asset refusé : {name[:80]!r}")
    return name


def _digest_from_asset(raw) -> str:
    """Extrait un SHA-256 de 64 hexadécimales (champ ``digest`` GitHub)."""
    text = str(raw or "").strip().lower()
    if ":" in text:
        prefix, text = text.split(":", 1)
        if prefix != "sha256":
            return ""
    return text if SHA256_RE.fullmatch(text) else ""


def check_latest(repo: str | None = None, *, explicit: bool = False) -> dict | None:
    """Retourne la dernière release STABLE si elle est plus récente que la locale.

    Toute donnée manquante ou invalide (draft, bêta, taille absente, SHA-256
    absent, URL non HTTPS) fait refuser la release : aucune mise à jour n'est
    proposée sur la base d'un JSON incomplet. En mode hors ligne, aucun appel
    réseau n'est effectué sauf demande explicite avec avertissement.
    """
    if not offline.guard("vérification de mise à jour", explicit=explicit):
        return None
    import json as _json
    import urllib.error
    import urllib.request

    slug = str(repo or config.GITHUB_REPO).strip()
    if not REPO_RE.fullmatch(slug):
        log(f"Mise à jour : dépôt invalide ({slug[:80]!r}).", "WARNING")
        return None
    url = f"https://api.github.com/repos/{slug}/releases/latest"
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=API_TIMEOUT_SECONDS) as response:
            if getattr(response, "status", 200) != 200:
                raise ValueError(f"HTTP {getattr(response, 'status', '?')}")
            data = _json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        log(f"Mise à jour : impossible de contacter GitHub ({exc})")
        return None
    if not isinstance(data, dict):
        log("Mise à jour : réponse GitHub inattendue.", "WARNING")
        return None
    if data.get("draft") or data.get("prerelease"):
        log("Mise à jour : draft/pré-release refusée (stable uniquement).")
        return None

    tag = str(data.get("tag_name") or "").strip()
    if not STABLE_TAG_RE.fullmatch(tag):
        log(f"Mise à jour : tag non stable refusé ({tag[:40]!r}).", "WARNING")
        return None
    if _version_key(tag) <= _version_key(config.VERSION):
        return None

    assets = data.get("assets")
    if not isinstance(assets, list):
        log("Mise à jour : liste d'assets absente.", "WARNING")
        return None
    candidates = [
        asset for asset in assets
        if isinstance(asset, dict)
        and str(asset.get("name") or "").lower().endswith(".exe")
    ]
    expected_name = "Installateur The Golden Clean.exe"
    exact = [asset for asset in candidates if str(asset.get("name")) == expected_name]
    if exact:
        asset = exact[0]
    elif len(candidates) == 1:
        asset = candidates[0]
    else:
        log("Mise à jour : aucun installateur unique identifiable dans la release.", "WARNING")
        return None

    try:
        name = _safe_asset_name(asset.get("name"))
        size = int(asset.get("size") or 0)
    except (TypeError, ValueError) as exc:
        log(f"Mise à jour : asset invalide ({exc}).", "WARNING")
        return None
    sha256 = _digest_from_asset(asset.get("digest"))
    download_url = str(asset.get("browser_download_url") or "")
    if not 0 < size <= MAX_UPDATE_BYTES:
        log("Mise à jour : taille d'asset absente ou hors limites — refus.", "WARNING")
        return None
    if not sha256:
        log("Mise à jour : SHA-256 absent de l'asset GitHub — refus.", "WARNING")
        return None
    if not _allowed_https(download_url):
        log("Mise à jour : URL de téléchargement non HTTPS GitHub — refus.", "WARNING")
        return None
    html_url = str(data.get("html_url") or f"https://github.com/{slug}/releases/tag/{tag}")
    if not _allowed_https(html_url):
        html_url = f"https://github.com/{slug}/releases/tag/{tag}"
    notes = str(data.get("body") or "")
    log(f"Mise à jour : release stable {tag} proposée ({size} octets, SHA-256 {sha256[:12]}…).")
    return {
        "version": tag.lstrip("v"),
        "notes": notes[:4000],
        "name": name,
        "url": download_url,
        "sha256": sha256.lower(),
        "size": size,
        "html_url": html_url,
    }


def fetch_recent_releases(
    limit: int | None = None, repo: str | None = None, *, explicit: bool = False
) -> list[dict]:
    """Deux dernières releases stables, telles que GitHub les fournit.

    Utilise le même endpoint HTTPS et les mêmes garde-fous que
    ``check_latest()``. Aucune valeur n'est calculée ni inventée : un champ
    absent reste vide et sera affiché comme « non fournie ». En cas d'erreur
    réseau, de JSON invalide ou de réponse inattendue, la liste est vide.
    """
    if not offline.guard("comparateur de versions", explicit=explicit):
        return []
    import urllib.error
    import urllib.request

    count = config.MAX_RELEASE_COMPARE if limit is None else max(0, min(10, int(limit)))
    if count == 0:
        return []
    slug = str(repo or config.GITHUB_REPO).strip()
    if not REPO_RE.fullmatch(slug):
        log(f"Comparateur : dépôt invalide ({slug[:80]!r}).", "WARNING")
        return []
    url = f"https://api.github.com/repos/{slug}/releases?per_page={count * 3}"
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=API_TIMEOUT_SECONDS) as response:
            if getattr(response, "status", 200) != 200:
                raise ValueError(f"HTTP {getattr(response, 'status', '?')}")
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        log(f"Comparateur : releases indisponibles ({exc})")
        return []
    if not isinstance(payload, list):
        log("Comparateur : réponse GitHub inattendue.", "WARNING")
        return []

    releases: list[dict] = []
    for item in payload:
        if len(releases) >= count:
            break
        if not isinstance(item, dict) or item.get("draft") or item.get("prerelease"):
            continue
        tag = str(item.get("tag_name") or "").strip()
        if not STABLE_TAG_RE.fullmatch(tag):
            continue
        assets = item.get("assets")
        candidates = [
            asset for asset in assets if isinstance(asset, dict)
            and str(asset.get("name") or "").lower().endswith(".exe")
        ] if isinstance(assets, list) else []
        expected_name = "Installateur The Golden Clean.exe"
        exact = [asset for asset in candidates if str(asset.get("name")) == expected_name]
        asset = exact[0] if exact else (candidates[0] if len(candidates) == 1 else {})
        try:
            name = _safe_asset_name(asset.get("name")) if asset else ""
            size = int(asset.get("size") or 0) if asset else 0
        except (TypeError, ValueError):
            name, size = "", 0
        download_url = str(asset.get("browser_download_url") or "") if asset else ""
        if not _allowed_https(download_url):
            download_url = ""
        html_url = str(item.get("html_url") or "")
        if not _allowed_https(html_url):
            html_url = f"https://github.com/{slug}/releases/tag/{tag}"
        releases.append(
            {
                "tag": tag,
                "date": str(item.get("published_at") or item.get("created_at") or "")[:40],
                "name": name,
                "size": size if 0 < size <= MAX_UPDATE_BYTES else 0,
                "sha256": _digest_from_asset(asset.get("digest")) if asset else "",
                "notes": str(item.get("body") or "")[:4000],
                "html_url": html_url,
                "download_url": download_url,
            }
        )
    return releases


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest().lower()


def _is_valid(path: Path, release: dict) -> bool:
    """Vérifie les valeurs de référence fournies (taille et/ou SHA-256).

    Sans référence, seul l'existence d'un fichier non vide est vérifiée ; ce
    cas sert uniquement aux appels internes sans métadonnées. Le lancement
    d'un installateur exige, lui, des références complètes (voir
    ``launch_installer``).
    """
    target = Path(path)
    if not target.is_file() or target.stat().st_size == 0:
        return False
    expected_size = int(release.get("size") or 0)
    if expected_size and target.stat().st_size != expected_size:
        return False
    expected_sha = str(release.get("sha256") or "").lower()
    if expected_sha and _sha256_of(target) != expected_sha:
        return False
    return True


def _atomic_write_history(entries: list[dict]) -> None:
    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = UPDATE_HISTORY_FILE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(UPDATE_HISTORY_FILE)


def load_update_history() -> list[dict]:
    """Historique réel des mises à jour ; liste vide si le fichier est cassé."""
    try:
        if not UPDATE_HISTORY_FILE.exists():
            return []
        data = json.loads(UPDATE_HISTORY_FILE.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(data, list):
            return []
        entries: list[dict] = []
        for item in data:
            if not isinstance(item, dict) or not str(item.get("path") or "").strip():
                continue
            entries.append(
                {
                    "date": str(item.get("date") or ""),
                    "version": str(item.get("version") or ""),
                    "size": int(item.get("size") or 0),
                    "sha256": str(item.get("sha256") or ""),
                    "path": str(item.get("path") or ""),
                    "name": str(item.get("name") or Path(str(item.get("path"))).name),
                    "state": str(item.get("state") or "Téléchargé"),
                    "html_url": str(item.get("html_url") or ""),
                    "url": str(item.get("url") or ""),
                    "install_date": str(item.get("install_date") or ""),
                }
            )
        return entries
    except Exception as exc:
        log(f"Lecture historique des mises à jour : {exc}", "WARNING")
        return []


def _entry_key(path) -> str:
    try:
        return str(Path(path).expanduser().resolve()).casefold()
    except OSError:
        return str(path).casefold()


def _upsert(entry: dict) -> list[dict]:
    entries = load_update_history()
    key = _entry_key(entry["path"])
    for index, existing in enumerate(entries):
        if _entry_key(existing["path"]) == key:
            entries[index] = entry
            break
    else:
        entries.insert(0, entry)
    entries = entries[: config.UPDATE_HISTORY_LIMIT]
    _atomic_write_history(entries)
    return entries


def record_download(release: dict, path: Path, digest: str) -> None:
    """Enregistre un téléchargement réellement vérifié."""
    target = Path(path)
    entry = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "version": str(release.get("version") or ""),
        "size": int(target.stat().st_size),
        "sha256": str(digest or "").lower(),
        "path": str(target),
        "name": target.name,
        "state": "Téléchargé",
        "html_url": str(release.get("html_url") or ""),
        "url": str(release.get("url") or ""),
        "install_date": "",
    }
    _upsert(entry)


def record_install_launched(path: Path) -> None:
    """Marque l'installateur réellement lancé (état 'Installation lancée')."""
    key = _entry_key(path)
    entries = load_update_history()
    found = False
    for entry in entries:
        if _entry_key(entry["path"]) == key:
            entry["state"] = "Installation lancée"
            entry["install_date"] = datetime.now().isoformat(timespec="seconds")
            found = True
    if not found:
        target = Path(path)
        entries.insert(
            0,
            {
                "date": entry_date_from_file(target),
                "version": "",
                "size": int(target.stat().st_size) if target.is_file() else 0,
                "sha256": "",
                "path": str(target),
                "name": target.name,
                "state": "Installation lancée",
                "html_url": "",
                "url": "",
                "install_date": datetime.now().isoformat(timespec="seconds"),
            },
        )
    _atomic_write_history(entries[: config.UPDATE_HISTORY_LIMIT])


def entry_date_from_file(path: Path) -> str:
    """Date ISO réelle d'un fichier, ou chaîne vide si indisponible."""
    try:
        return datetime.fromtimestamp(Path(path).stat().st_mtime).isoformat(timespec="seconds")
    except OSError:
        return ""


def _journal_events() -> dict[str, dict]:
    """Événements de mise à jour réellement présents dans le journal local."""
    events: dict[str, dict] = {}
    try:
        lines = config.LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return events
    for line in lines:
        if not line.startswith("[") or "]" not in line:
            continue
        stamp_end = line.find("]")
        stamp = line[1:stamp_end].strip()
        message = line[stamp_end + 1:].strip()
        if "Mise à jour" not in message:
            continue
        path_match = re.search(r"([A-Za-z]:\\[^\s)]+\.exe)", message, re.IGNORECASE)
        path = path_match.group(1) if path_match else ""
        if not path or not Path(path).is_file():
            continue
        key = _entry_key(path)
        version_match = re.search(r"version\s+(\d+\.\d+\.\d+)", message, re.IGNORECASE)
        launched = "installation lancée" in message.lower() or "installateur prêt" in message.lower()
        previous = events.get(key, {"date": stamp, "version": "", "state": "Téléchargé"})
        if version_match:
            previous["version"] = version_match.group(1)
        if launched:
            previous["state"] = "Installation lancée"
        previous["date"] = previous["date"] or stamp
        events[key] = previous
    return events


def collect_update_history(compute_hashes: bool = True) -> list[dict]:
    """Historique complet et factuel : registre local + dossier + journal.

    ``compute_hashes=False`` évite de hacher les fichiers non enregistrés
    (appel possible sur le thread UI). Les doublons sont fusionnés par chemin
    réel : aucun événement n'est compté deux fois.
    """
    entries = load_update_history()
    seen = {_entry_key(entry["path"]): entry for entry in entries}
    try:
        files = sorted(
            path for path in UPDATE_DIR.glob("*.exe")
            if path.is_file() and not path.is_symlink()
        )
    except OSError:
        files = []
    for path in files:
        key = _entry_key(path)
        if key in seen:
            continue
        digest = _sha256_of(path) if compute_hashes else ""
        entry = {
            "date": entry_date_from_file(path),
            "version": "",
            "size": int(path.stat().st_size),
            "sha256": digest,
            "path": str(path),
            "name": path.name,
            "state": "Fichier présent (non vérifié)",
            "html_url": "",
            "url": "",
            "install_date": "",
        }
        entries.append(entry)
        seen[key] = entry
    for key, event in _journal_events().items():
        entry = seen.get(key)
        if entry is None:
            target = Path(event.get("path", key))
            entry = {
                "date": event.get("date", ""),
                "version": event.get("version", ""),
                "size": int(target.stat().st_size) if target.is_file() else 0,
                "sha256": "",
                "path": str(target),
                "name": target.name,
                "state": event.get("state", "Téléchargé"),
                "html_url": "",
                "url": "",
                "install_date": "",
            }
            entries.append(entry)
            seen[key] = entry
        elif event.get("state") == "Installation lancée":
            entry["state"] = "Installation lancée"
        if event.get("version") and not entry.get("version"):
            entry["version"] = event["version"]
    entries.sort(key=lambda item: str(item.get("date") or ""), reverse=True)
    return entries[: config.UPDATE_HISTORY_LIMIT]


def download_release(release: dict, *, explicit: bool = False) -> Path:
    """Télécharge et vérifie l'installateur avec écriture atomique."""
    if not offline.guard("téléchargement de mise à jour", explicit=explicit):
        raise ValueError(offline.BLOCK_MESSAGE)
    import urllib.error
    import urllib.request

    if not isinstance(release, dict) or not _allowed_https(release.get("url")):
        raise ValueError("URL de téléchargement absente ou non HTTPS GitHub.")
    try:
        name = _safe_asset_name(release.get("name"))
        expected_size = int(release.get("size") or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Métadonnées de release invalides : {exc}") from None
    expected_sha = str(release.get("sha256") or "").strip().lower()
    if not 0 < expected_size <= MAX_UPDATE_BYTES or not SHA256_RE.fullmatch(expected_sha):
        raise ValueError("Taille ou SHA-256 de référence invalide : téléchargement refusé.")

    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    target = UPDATE_DIR / name
    if target.is_symlink():
        raise ValueError("Cible de mise à jour symbolique refusée.")
    if _is_valid(target, {"size": expected_size, "sha256": expected_sha}):
        if not any(_entry_key(item["path"]) == _entry_key(target) for item in load_update_history()):
            record_download(release, target, expected_sha)
        log(f"Mise à jour déjà téléchargée et vérifiée : {target}")
        return target

    part = UPDATE_DIR / f"{name}.part"
    part.unlink(missing_ok=True)
    request = urllib.request.Request(release["url"], headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    received = 0
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response, \
                part.open("wb") as output:
            if getattr(response, "status", 200) != 200:
                raise ValueError(f"HTTP {getattr(response, 'status', '?')} au téléchargement.")
            declared = response.headers.get("Content-Length")
            if declared and int(declared) != expected_size:
                raise ValueError("Taille annoncée différente de la release : téléchargement refusé.")
            while True:
                chunk = response.read(CHUNK_BYTES)
                if not chunk:
                    break
                received += len(chunk)
                if received > expected_size:
                    raise ValueError("Taille reçue supérieure à la release : téléchargement refusé.")
                output.write(chunk)
                digest.update(chunk)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Téléchargement impossible : {exc}") from None

    actual_sha = digest.hexdigest().lower()
    if received != expected_size or actual_sha != expected_sha:
        part.unlink(missing_ok=True)
        raise ValueError("Taille ou SHA-256 invalide : installation refusée.")
    part.replace(target)
    record_download(release, target, actual_sha)
    log(f"Mise à jour téléchargée et vérifiée : {target}")
    return target


def launch_installer(installer: Path, release: dict | None = None) -> bool:
    """Lance l'installateur avec élévation UAC, uniquement s'il est vérifié.

    Le fichier doit se trouver dans le dossier de mises à jour, ne pas être un
    lien, et correspondre à des références de taille ET de SHA-256 enregistrées
    lors du téléchargement (ou fournies explicitement par l'appelant).
    """
    path = Path(installer).expanduser()
    if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".exe":
        log("Mise à jour : installateur absent, illisible ou hors format.")
        return False
    try:
        path.resolve().relative_to(UPDATE_DIR.resolve())
    except ValueError:
        log("Mise à jour : installateur hors du dossier réservé aux mises à jour.", "WARNING")
        return False

    reference = dict(release or {})
    if not reference:
        key = _entry_key(path)
        for entry in load_update_history():
            if _entry_key(entry["path"]) == key:
                reference = {"size": entry["size"], "sha256": entry["sha256"]}
                break
    if not int(reference.get("size") or 0) or not SHA256_RE.fullmatch(
        str(reference.get("sha256") or "").lower()
    ):
        log("Mise à jour : aucune référence vérifiée pour cet installateur — lancement refusé.", "WARNING")
        return False
    if not _is_valid(path, reference):
        log("Mise à jour : installateur modifié depuis le téléchargement — lancement refusé.", "WARNING")
        return False

    try:
        result = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", str(path), "--silent --update", str(path.parent), 1
        )
        launched = int(result) > 32
    except Exception as exc:
        log(f"Mise à jour : lancement impossible ({exc})")
        return False
    if launched:
        record_install_launched(path)
        log(f"Mise à jour : installation lancée (UAC) — {path}.")
    else:
        log(f"Mise à jour : lancement refusé ou annulé (UAC) — {path}.")
    return launched
