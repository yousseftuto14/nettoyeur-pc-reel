"""Journal local horodaté des événements de permission et de service.

Fichier : ``%APPDATA%\\The Golden Clean\\permission_history.json``.

Catégories enregistrées : élévations UAC, demandes d'accès USB/LAN,
notifications Windows, imports non signés et activations de services internes.
Chaque entrée provient d'un appel réel : aucun événement fictif, aucune
télémétrie, aucun envoi réseau. Écriture atomique, verrou interne, rotation
bornée et validation à la lecture (repli sûr si le fichier est corrompu).
"""

from __future__ import annotations

import csv
import io
import json
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import config
from .utils import log

HISTORY_FILE = config.PERMISSION_HISTORY_FILE
MAX_ENTRIES = config.PERMISSION_HISTORY_LIMIT

EVENT_UAC = "UAC"
EVENT_USB = "USB"
EVENT_LAN = "LAN"
EVENT_NOTIFICATION = "NOTIFICATION"
EVENT_IMPORT = "IMPORT"
EVENT_SERVICE = "SERVICE"
EVENT_TYPES = (
    EVENT_UAC, EVENT_USB, EVENT_LAN, EVENT_NOTIFICATION, EVENT_IMPORT, EVENT_SERVICE,
)

STATUS_REQUEST = "demandé"
STATUS_DONE = "effectué"
STATUS_REFUSED = "refusé"
STATUS_UNAVAILABLE = "indisponible"
MAX_DETAIL_CHARS = 300
MAX_ACTION_CHARS = 120

_LOCK = threading.Lock()


@contextmanager
def _file_lock():
    """Verrou de fichier court (5 s max), jamais une attente infinie."""
    handle = None
    locked = False
    try:
        import msvcrt  # Windows uniquement
    except ImportError:
        msvcrt = None  # type: ignore[assignment]
    try:
        if msvcrt is not None:
            try:
                lock_path = Path(str(HISTORY_FILE) + ".lock")
                lock_path.parent.mkdir(parents=True, exist_ok=True)
                handle = lock_path.open("a+b")
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    try:
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        locked = True
                        break
                    except OSError:
                        time.sleep(0.05)
            except OSError as exc:
                log(f"Journal permissions : verrou indisponible ({exc}).", "WARNING")
        yield
    finally:
        if handle is not None:
            if locked and msvcrt is not None:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            try:
                handle.close()
            except OSError:
                pass


def _text(value, limit: int) -> str:
    """Normalise un texte journalisé (une ligne, bornée, sans contrôle)."""
    return " ".join(str(value or "").split())[:limit]


def _entry_key(entry: dict) -> tuple:
    return (
        str(entry.get("timestamp", "")),
        str(entry.get("type", "")),
        str(entry.get("action", "")),
        str(entry.get("detail", "")),
    )


def load(limit: int | None = None) -> list[dict]:
    """Retourne les entrées valides, même si le fichier est vide ou corrompu."""
    try:
        if not HISTORY_FILE.exists():
            return []
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8", errors="replace"))
        entries = data.get("entries") if isinstance(data, dict) else data
        if not isinstance(entries, list):
            return []
        clean: list[dict] = []
        for item in entries:
            if not isinstance(item, dict):
                continue
            kind = str(item.get("type", "")).strip().upper()
            if kind not in EVENT_TYPES:
                continue
            timestamp = _text(item.get("timestamp"), 40)
            try:
                datetime.fromisoformat(timestamp)
            except (ValueError, TypeError):
                continue
            action = _text(item.get("action"), MAX_ACTION_CHARS)
            if not action:
                continue
            clean.append(
                {
                    "timestamp": timestamp,
                    "type": kind,
                    "action": action,
                    "detail": _text(item.get("detail"), MAX_DETAIL_CHARS),
                    "status": _text(item.get("status"), 40) or STATUS_DONE,
                }
            )
        return clean[-max(1, int(limit)):] if limit else clean
    except Exception as exc:
        log(f"Lecture journal des permissions : {exc}", "WARNING")
        return []


def _atomic_write(entries: list[dict]) -> None:
    config.ensure_app_dirs()
    temporary = Path(str(HISTORY_FILE) + ".tmp")
    temporary.write_text(
        json.dumps(
            {"version": 1, "entries": entries[-MAX_ENTRIES:]},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    temporary.replace(HISTORY_FILE)


def record(
    kind: str,
    action: str,
    detail: str = "",
    status: str = STATUS_DONE,
) -> dict | None:
    """Ajoute un événement réel et retourne l'entrée créée.

    Une catégorie inconnue ou une action vide est refusée : le journal ne
    contient que des événements qualifiés, jamais de lignes de remplissage.
    """
    category = str(kind or "").strip().upper()
    if category not in EVENT_TYPES:
        return None
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "type": category,
        "action": _text(action, MAX_ACTION_CHARS),
        "detail": _text(detail, MAX_DETAIL_CHARS),
        "status": _text(status, 40) or STATUS_DONE,
    }
    if not entry["action"]:
        return None
    with _LOCK:
        with _file_lock():
            entries = load()
            if entries and _entry_key(entries[-1]) == _entry_key(entry):
                return entries[-1]  # idempotence : pas de doublon au même instant
            entries.append(entry)
            _atomic_write(entries)
    return entry


def clear() -> None:
    """Efface le journal local (action explicite, jamais automatique)."""
    with _LOCK:
        with _file_lock():
            _atomic_write([])


def _csv_cell(value) -> str:
    """Protège un export CSV contre l'injection de formule."""
    text = _text(value, MAX_DETAIL_CHARS)
    if text[:1] in ("=", "+", "-", "@"):
        text = "'" + text
    return text


def export_text(entries=None) -> str:
    """Export TXT lisible, horodaté, sans donnée inventée."""
    rows = list(entries if entries is not None else load())
    if not rows:
        return "Aucun événement enregistré.\n"
    lines = ["JOURNAL DES PERMISSIONS — The Golden Clean"]
    for item in rows:
        lines.append(
            f"[{item['timestamp']}] {item['type']} · {item['action']} "
            f"· {item['status']} · {item['detail']}"
        )
    return "\n".join(lines) + "\n"


def export_json(entries=None) -> str:
    """Export JSON UTF-8 (format versionné, rétrocompatible)."""
    rows = list(entries if entries is not None else load())
    return json.dumps(
        {"version": 1, "application": "The Golden Clean", "entries": rows},
        ensure_ascii=False,
        indent=2,
    ) + "\n"


def export_csv(entries=None) -> str:
    """Export CSV avec en-tête et cellules protégées."""
    rows = list(entries if entries is not None else load())
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["horodatage", "type", "action", "statut", "detail"])
    for item in rows:
        writer.writerow(
            [
                _csv_cell(item.get("timestamp")),
                _csv_cell(item.get("type")),
                _csv_cell(item.get("action")),
                _csv_cell(item.get("status")),
                _csv_cell(item.get("detail")),
            ]
        )
    return buffer.getvalue()
