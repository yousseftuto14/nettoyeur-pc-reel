"""Synchronisation locale LAN — settings / profils / historique uniquement.

Serveur HTTP local (``ThreadingHTTPServer``) avec jeton aléatoire généré à
chaque démarrage et transmis dans l'en-tête ``X-TGC-Token``. Aucune découverte
Internet, aucun envoi automatique, aucun journal, aucun secret, aucun fichier
système, aucune commande à distance : seuls trois objets de préférences
peuvent être lus (``/pull``) ou écrits (``/push``).

Format JSON exact, identique côté PC et Android :
    {"settings": {...},
     "profiles": [{"name": str, "task_ids": [str]}],
     "history": [{"time": str, "bytes": int, "source": str}]}

Côté Android, ``source`` peut être absent dans ``history`` ; il est alors
remplacé par ``sync-lan`` de façon explicite. Les entrées écrites conservent
les valeurs réelles reçues : aucun chiffre n'est inventé.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
import secrets
import shutil
import socket
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from . import clean_history, cleaner, clean_profiles, config, preferences_io, settings
from .utils import log
from .version import VERSION

DEFAULT_PORT = 8420
TOKEN_HEADER = "X-TGC-Token"
MAX_BODY_BYTES = 2 * 1024 * 1024
TIMEOUT_SECONDS = 8
MAX_STRING_CHARS = 512
_HISTORY_SOURCE = "sync-lan"
_APPLY_LOCK = threading.Lock()

_SETTING_KEYS = frozenset(settings.DEFAULTS)
_BOOL_KEYS = frozenset(
    key for key, value in settings.DEFAULTS.items() if isinstance(value, bool)
)
_COLOR_KEYS = frozenset(settings.CUSTOM_COLOR_KEYS)
_TASK_IDS = frozenset(task.id for task in cleaner.get_tasks())


# ---------------------------------------------------------------------------
# Validation stricte du format (aucune clé inconnue, tailles bornées).
# ---------------------------------------------------------------------------
def validate_host(host) -> str:
    """N'accepte qu'une adresse IPv4 locale/privée (jamais une IP publique)."""
    text = str(host or "").strip()
    try:
        address = ipaddress.IPv4Address(text)
    except ValueError as exc:
        raise ValueError("Adresse IPv4 invalide.") from exc
    if not (address.is_private or address.is_loopback or address.is_link_local):
        raise ValueError("Seule une adresse LAN privée est autorisée.")
    return text


def validate_port(port) -> int:
    try:
        value = int(str(port or "").strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("Port invalide (1 – 65535).") from exc
    if not 1 <= value <= 65535:
        raise ValueError("Port hors limites (1 – 65535).")
    return value


def _text(value, key: str, maximum: int = MAX_STRING_CHARS) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"Texte invalide pour « {key} ».")
    return value.strip()


def validate_payload(data) -> dict:
    """Valide un objet d'échange et retourne une copie normalisée."""
    if not isinstance(data, dict):
        raise ValueError("Le paquet doit être un objet JSON.")
    allowed_top = {"settings", "profiles", "history"}
    if set(data) != allowed_top:
        raise ValueError("Clés autorisées : settings, profiles, history uniquement.")
    incoming_settings = data["settings"]
    if not isinstance(incoming_settings, dict):
        raise ValueError("« settings » doit être un objet.")
    clean_settings: dict = {}
    for key, value in incoming_settings.items():
        if key not in _SETTING_KEYS:
            raise ValueError(f"Préférence non autorisée : {key!r}.")
        if key in _BOOL_KEYS:
            if not isinstance(value, bool):
                raise ValueError(f"« {key} » doit être un booléen.")
        elif key in _COLOR_KEYS:
            color = settings.normalize_hex_color(value)
            if not color or color != str(value).strip():
                raise ValueError(f"« {key} » doit être une couleur #RRGGBB.")
            value = color
        elif key == "appearance":
            if value not in settings.APPEARANCE_MODES:
                raise ValueError("Apparence inconnue.")
        elif key == "font_scale":
            if value not in settings.FONT_SCALES:
                raise ValueError("Facteur de police inconnu.")
        elif isinstance(value, str):
            if key == "last_auto_clean":
                value = value.strip()
                if len(value) > 40:
                    raise ValueError("Date de nettoyage automatique trop longue.")
                if value:
                    try:
                        datetime.strptime(value, "%Y-%m-%d")
                    except ValueError as exc:
                        raise ValueError("Date de nettoyage automatique invalide.") from exc
            else:
                value = _text(value, key)
        elif not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError(f"Type invalide pour « {key} ».")
        clean_settings[key] = value

    raw_profiles = data["profiles"]
    if not isinstance(raw_profiles, list) or len(raw_profiles) > clean_profiles.MAX_PROFILES:
        raise ValueError("« profiles » doit être une liste de 100 profils maximum.")
    clean_profiles_list: list[dict] = []
    seen: set[str] = set()
    for item in raw_profiles:
        if not isinstance(item, dict) or set(item) != {"name", "task_ids"}:
            raise ValueError("Profil invalide (name et task_ids attendus).")
        name = _text(item["name"], "nom de profil", clean_profiles.MAX_NAME_LENGTH)
        key = name.casefold()
        if key in seen:
            raise ValueError(f"Profil en double : {name!r}.")
        seen.add(key)
        task_ids = item["task_ids"]
        if not isinstance(task_ids, list) or len(task_ids) > clean_profiles.MAX_TASKS_PER_PROFILE:
            raise ValueError("Liste de tâches invalide pour un profil.")
        checked: list[str] = []
        for task_id in task_ids:
            if not isinstance(task_id, str) or task_id not in _TASK_IDS:
                raise ValueError(f"Tâche inconnue dans un profil : {task_id!r}.")
            if task_id not in checked:
                checked.append(task_id)
        clean_profiles_list.append({"name": name, "task_ids": checked})

    raw_history = data["history"]
    if not isinstance(raw_history, list) or len(raw_history) > clean_history.MAX_ENTRIES:
        raise ValueError("« history » doit être une liste de 300 entrées maximum.")
    clean_history_list: list[dict] = []
    for item in raw_history:
        if not isinstance(item, dict) or not set(item) <= {"time", "bytes", "source"}:
            raise ValueError("Entrée d'historique invalide.")
        entry_time = _text(item.get("time"), "time", 40)
        bytes_value = item.get("bytes")
        if isinstance(bytes_value, bool) or not isinstance(bytes_value, int) or bytes_value < 0:
            raise ValueError("« bytes » doit être un entier positif ou nul.")
        source = item.get("source", _HISTORY_SOURCE)
        source = _text(source, "source", 64)
        clean_history_list.append(
            {"time": entry_time, "bytes": bytes_value, "source": source}
        )

    return {
        "settings": clean_settings,
        "profiles": clean_profiles_list,
        "history": clean_history_list,
    }


# ---------------------------------------------------------------------------
# Lecture / écriture locale (jamais de journal ni de secrets).
# ---------------------------------------------------------------------------
def local_payload() -> dict:
    """Construit le paquet à partir des fichiers réels de cette machine."""
    current = settings.load()
    payload_settings = {key: current[key] for key in _SETTING_KEYS if key in current}
    history = [
        {
            "time": str(entry.get("timestamp", ""))[:40],
            "bytes": int(entry.get("freed_bytes", 0)),
            "source": str(entry.get("source", "nettoyage"))[:64],
        }
        for entry in clean_history.load()
    ]
    return {
        "settings": payload_settings,
        "profiles": clean_profiles.list_profiles(),
        "history": history,
    }


def payload_size(payload: dict) -> int:
    return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def _backup_current() -> str:
    """Sauvegarde préalable via preferences_io, plus l'historique de nettoyage."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = config.BACKUP_DIR / "lan_sync" / stamp
    folder.mkdir(parents=True, exist_ok=True)
    preferences_io.export_preferences(folder / "preferences.json")
    if config.CLEAN_HISTORY_FILE.exists():
        try:
            shutil.copy2(config.CLEAN_HISTORY_FILE, folder / "clean_history.json")
        except OSError as exc:
            log(f"LAN : sauvegarde historique impossible ({exc})", "WARNING")
    log(f"LAN : sauvegarde préalable dans {folder}.")
    return str(folder)


def apply_payload(data) -> dict:
    """Valide puis écrit settings/profiles/history après sauvegarde complète."""
    payload = validate_payload(data)
    with _APPLY_LOCK:
        backup_dir = _backup_current()
        merged = settings.load()
        merged.update(payload["settings"])
        settings.save(merged, source="sync LAN")
        clean_profiles.save_profiles(payload["profiles"])
        entries = [
            {
                "timestamp": item["time"],
                "freed_bytes": item["bytes"],
                "deleted_count": 0,
                "tasks": 0,
                "source": item["source"],
            }
            for item in payload["history"]
        ]
        clean_history.save_entries(entries[-clean_history.MAX_ENTRIES:])
    log(
        f"LAN : réception validée — {len(payload['settings'])} réglage(s), "
        f"{len(payload['profiles'])} profil(s), {len(payload['history'])} entrée(s). "
        f"Sauvegarde : {backup_dir}"
    )
    return {
        "ok": True,
        "backup_dir": backup_dir,
        "settings": len(payload["settings"]),
        "profiles": len(payload["profiles"]),
        "history": len(payload["history"]),
    }


def local_ip() -> str:
    """Meilleure IP LAN locale estimée sans aucun trafic réseau."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 80))  # adresse de documentation, aucun paquet
            candidate = probe.getsockname()[0]
        if validate_host(candidate):
            return candidate
    except OSError:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"


# ---------------------------------------------------------------------------
# Serveur local
# ---------------------------------------------------------------------------
class _RequestHandler(BaseHTTPRequestHandler):
    server_version = "TGC-LAN/1.0"
    protocol_version = "HTTP/1.1"

    def setup(self) -> None:  # type: ignore[override]
        super().setup()
        self.connection.settimeout(TIMEOUT_SECONDS)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        # Jamais de jeton dans les logs : seuls la méthode et le chemin sont tracés.
        log(f"LAN HTTP : {format % args}", "DEBUG")

    def _authorized(self) -> bool:
        supplied = str(self.headers.get(TOKEN_HEADER, ""))
        return hmac.compare_digest(supplied, str(self.server.tgc_token))  # type: ignore[attr-defined]

    def _json(self, payload: dict, status: int = 200) -> None:
        if status >= 400:
            # Les corps rejetés peuvent ne pas avoir été lus : on ferme la
            # connexion HTTP/1.1 pour éviter toute désynchronisation.
            self.close_connection = True
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionError):
            pass

    def _deny(self) -> None:
        self._json({"ok": False, "error": "Jeton absent ou invalide."}, 401)

    def do_GET(self) -> None:  # noqa: N802
        if not self._authorized():
            self._deny()
            return
        path = urlsplit(self.path).path
        if path == "/status":
            self._json(
                {
                    "ok": True,
                    "app": "The Golden Clean",
                    "version": VERSION,
                    "endpoints": ["status", "pull", "push"],
                }
            )
        elif path == "/pull":
            try:
                self._json(local_payload())
                log("LAN : pull servi à un pair autorisé.")
            except Exception as exc:
                log(f"LAN : pull impossible ({exc})", "WARNING")
                self._json({"ok": False, "error": "Lecture impossible."}, 500)
        else:
            self._json({"ok": False, "error": "Endpoint inconnu."}, 404)

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorized():
            self._deny()
            return
        if urlsplit(self.path).path != "/push":
            self._json({"ok": False, "error": "Endpoint inconnu."}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json({"ok": False, "error": "Content-Length invalide."}, 400)
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            self._json({"ok": False, "error": "Corps absent ou trop volumineux (2 Mo max)."}, 413)
            return
        try:
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, OSError) as exc:
            log(f"LAN : push illisible ({exc})", "WARNING")
            self._json({"ok": False, "error": "JSON illisible."}, 400)
            return
        try:
            result = apply_payload(data)
        except ValueError as exc:
            log(f"LAN : push refusé ({exc})", "WARNING")
            self._json({"ok": False, "error": str(exc)}, 400)
        except Exception as exc:
            log(f"LAN : push impossible ({exc})", "WARNING")
            self._json({"ok": False, "error": "Écriture impossible."}, 500)
        else:
            self._json(result)


class LanServer:
    """Serveur LAN minimal, démarré et arrêté explicitement par l'utilisateur."""

    def __init__(self, host: str, port: int | str = DEFAULT_PORT) -> None:
        self.host = validate_host(host)
        self.port = validate_port(port)
        self.token = secrets.token_urlsafe(24)  # jamais persisté, affiché une seule fois
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        httpd = ThreadingHTTPServer((self.host, self.port), _RequestHandler)
        httpd.daemon_threads = True
        httpd.tgc_token = self.token  # type: ignore[attr-defined]
        thread = threading.Thread(
            target=httpd.serve_forever, kwargs={"poll_interval": 0.25},
            daemon=True, name="tgc-lan-server",
        )
        thread.start()
        self._httpd, self._thread = httpd, thread
        log(f"LAN : serveur démarré sur {self.host}:{self.port} (jeton non journalisé).")

    def stop(self) -> None:
        httpd, thread = self._httpd, self._thread
        self._httpd, self._thread = None, None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
        if thread is not None:
            thread.join(timeout=3)
        log("LAN : serveur arrêté.")


# ---------------------------------------------------------------------------
# Client (aucun appel automatique : uniquement depuis un bouton explicite).
# ---------------------------------------------------------------------------
def _request(path: str, host: str, port: int | str, token: str, payload: dict | None = None) -> dict:
    address = validate_host(host)
    number = validate_port(port)
    secret = str(token or "").strip()
    if len(secret) < 16 or len(secret) > 256:
        raise ValueError("Jeton du pair invalide.")
    data = None
    headers = {TOKEN_HEADER: secret, "Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if len(data) > MAX_BODY_BYTES:
            raise ValueError("Paquet trop volumineux (2 Mo max).")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = Request(
        f"http://{address}:{number}{path}", data=data, headers=headers,
        method="POST" if payload is not None else "GET",
    )
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - LAN explicite
        raw = response.read(MAX_BODY_BYTES + 1)
    if len(raw) > MAX_BODY_BYTES:
        raise ValueError("Réponse du pair trop volumineuse (2 Mo max).")
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Réponse JSON illisible du pair.") from exc
    if not isinstance(result, dict) or not result.get("ok", True):
        raise ValueError(str(result.get("error", "Réponse invalide du pair.")))
    return result


def status(host: str, port: int | str, token: str) -> dict:
    """Interroge /status d'un pair autorisé."""
    return _request("/status", host, port, token)


def pull(host: str, port: int | str, token: str) -> dict:
    """Récupère et valide strictement les préférences d'un pair."""
    result = _request("/pull", host, port, token)
    return validate_payload(result)


def push(host: str, port: int | str, token: str, payload: dict | None = None) -> dict:
    """Envoie le format convenu à un pair (confirmation demandée par l'UI)."""
    data = validate_payload(local_payload() if payload is None else payload)
    return _request("/push", host, port, token, data)
