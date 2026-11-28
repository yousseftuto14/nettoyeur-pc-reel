"""Historique local et horodaté de chaque changement de réglage.

Fichier : ``%APPDATA%\\The Golden Clean\\settings_history.json``.

Chaque entrée contient : horodatage ISO 8601, clé, ancienne valeur, nouvelle
valeur et source. Écriture atomique (temporaire puis remplacement), verrou
interne et verrou de fichier court, validation à la lecture et rotation bornée.
Aucun réseau, aucune télémétrie, aucune dépendance tierce.
"""

from __future__ import annotations

import csv
import json
import math
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import config
from .utils import log

HISTORY_FILE = config.SETTINGS_HISTORY_FILE
MAX_ENTRIES = 400
MAX_KEY_CHARS = 120
MAX_SOURCE_CHARS = 64
MAX_STRING_CHARS = 256
MAX_COLLECTION_ITEMS = 20
LOCK_WAIT_SECONDS = 5.0

_LOCK = threading.Lock()

try:  # msvcrt n'existe que sous Windows : repli propre sur les autres OS
    import msvcrt
except ImportError:  # pragma: no cover - unavailable hors Windows
    msvcrt = None  # type: ignore[assignment]


def _sanitize(value, depth: int = 0) -> object:
    """Réduit toute valeur à un type JSON sûr et borné avant stockage."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value if abs(value) < 10 ** 15 else str(value)[:MAX_STRING_CHARS]
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)[:MAX_STRING_CHARS]
    if isinstance(value, str):
        return str(value)[:MAX_STRING_CHARS]
    if depth >= 2:
        return str(value)[:MAX_STRING_CHARS]
    if isinstance(value, (list, tuple)):
        return [_sanitize(item, depth + 1) for item in list(value)[:MAX_COLLECTION_ITEMS]]
    if isinstance(value, dict):
        result = {}
        for key, item in list(value.items())[:MAX_COLLECTION_ITEMS]:
            result[str(key)[:MAX_KEY_CHARS]] = _sanitize(item, depth + 1)
        return result
    return str(value)[:MAX_STRING_CHARS]


def _same(left, right) -> bool:
    """Comparaison structurelle stable, sans dépendre de l'ordre des clés."""
    try:
        return json.dumps(left, sort_keys=True, ensure_ascii=False) == json.dumps(
            right, sort_keys=True, ensure_ascii=False
        )
    except (TypeError, ValueError):
        return str(left) == str(right)


@contextmanager
def _file_lock():
    """Verrou de fichier court (5 s max), jamais une attente infinie."""
    handle = None
    locked = False
    try:
        lock_path = Path(str(HISTORY_FILE) + ".lock")
        if msvcrt is not None:
            try:
                lock_path.parent.mkdir(parents=True, exist_ok=True)
                handle = lock_path.open("a+b")
                deadline = time.monotonic() + LOCK_WAIT_SECONDS
                while time.monotonic() < deadline:
                    try:
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        locked = True
                        break
                    except OSError:
                        time.sleep(0.05)
                if not locked:
                    log("Historique réglages : verrou de fichier non obtenu (5 s).", "WARNING")
            except OSError as exc:
                log(f"Historique réglages : verrou indisponible ({exc}).", "WARNING")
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
            key = str(item.get("key", ""))[:MAX_KEY_CHARS].strip()
            if not key:
                continue
            timestamp = str(item.get("timestamp", ""))[:40]
            try:
                datetime.fromisoformat(timestamp)
            except (ValueError, TypeError):
                continue
            clean.append(
                {
                    "timestamp": timestamp,
                    "key": key,
                    "old_value": _sanitize(item.get("old_value")),
                    "new_value": _sanitize(item.get("new_value")),
                    "source": str(item.get("source", "application"))[:MAX_SOURCE_CHARS],
                }
            )
        return clean[-max(1, int(limit)):] if limit else clean
    except Exception as exc:
        log(f"Lecture historique des réglages : {exc}", "WARNING")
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


def diff_snapshots(before, after) -> list[dict]:
    """Calcule les changements réels entre deux dictionnaires de réglages."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return []
    changes: list[dict] = []
    for key in sorted(set(before) | set(after)):
        old, new = before.get(key), after.get(key)
        if _same(old, new):
            continue
        changes.append(
            {
                "key": str(key)[:MAX_KEY_CHARS],
                "old_value": _sanitize(old),
                "new_value": _sanitize(new),
            }
        )
    return changes


def record_changes(changes: list[dict], source: str = "application") -> int:
    """Ajoute chaque changement avec l'heure ISO courante ; retourne le nombre écrit."""
    valid = [item for item in changes if isinstance(item, dict) and str(item.get("key", "")).strip()]
    if not valid:
        return 0
    origin = str(source or "application")[:MAX_SOURCE_CHARS]
    timestamp = datetime.now().isoformat(timespec="seconds")
    with _LOCK:
        with _file_lock():
            entries = load()
            for item in valid:
                entries.append(
                    {
                        "timestamp": timestamp,
                        "key": str(item["key"])[:MAX_KEY_CHARS],
                        "old_value": _sanitize(item.get("old_value")),
                        "new_value": _sanitize(item.get("new_value")),
                        "source": origin,
                    }
                )
            try:
                _atomic_write(entries)
            except Exception as exc:
                log(f"Écriture historique des réglages : {exc}", "WARNING")
                return 0
    log(f"Historique réglages : {len(valid)} changement(s) enregistré(s) ({origin}).", "DEBUG")
    return len(valid)


def record_snapshots(before, after, source: str = "application") -> int:
    """Enregistre la différence entre deux états complets de réglages."""
    return record_changes(diff_snapshots(before, after), source)


def read_json_file(path: str | Path) -> dict | None:
    """Lit un fichier JSON de réglages ; ``None`` s'il est absent ou invalide."""
    try:
        target = Path(path)
        if not target.exists():
            return None
        data = json.loads(target.read_text(encoding="utf-8", errors="replace"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError) as exc:
        log(f"Lecture réglages pour historique : {exc}", "WARNING")
        return None


def record_file_change(path: str | Path, before, source: str) -> int:
    """Enregistre l'écart entre un état mémorisé et le fichier à cet instant."""
    return record_snapshots(before, read_json_file(path), source)


def filter_entries(
    entries: list[dict],
    key: str = "",
    source: str = "",
    text: str = "",
    start: str = "",
    end: str = "",
) -> list[dict]:
    """Filtre réel et borné : clé, source, texte libre et intervalle ISO."""
    key_text = str(key or "").strip().casefold()
    source_text = str(source or "").strip().casefold()
    needle = str(text or "").strip().casefold()
    first = str(start or "").strip()
    last = str(end or "").strip()
    result: list[dict] = []
    for item in entries:
        if key_text and key_text not in str(item.get("key", "")).casefold():
            continue
        if source_text and source_text not in str(item.get("source", "")).casefold():
            continue
        stamp = str(item.get("timestamp", ""))
        if first and stamp[:10] < first:
            continue
        if last and stamp[:10] > last:
            continue
        if needle:
            joined = json.dumps(item, ensure_ascii=False, default=str).casefold()
            if needle not in joined:
                continue
        result.append(item)
    return result


def format_entry(item: dict) -> str:
    """Ligne TXT lisible, sans valeur inventée."""
    if not isinstance(item, dict):
        return ""
    return (
        f"{item.get('timestamp', '')}  |  {item.get('key', '')}  |  "
        f"{json.dumps(item.get('old_value'), ensure_ascii=False)} → "
        f"{json.dumps(item.get('new_value'), ensure_ascii=False)}  |  "
        f"{item.get('source', '')}"
    )


def _csv_cell(value) -> str:
    """Empêche l'interprétation des formules dans Excel (injection CSV)."""
    text = str(value if value is not None else "")
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def export(entries: list[dict], target: str | Path, kind: str = "json") -> tuple[bool, str]:
    """Exporte les entrées filtrées en TXT, JSON ou CSV (UTF-8 sans BOM)."""
    mode = str(kind or "json").lower()
    if mode not in ("txt", "json", "csv"):
        return False, "Format d'export inconnu."
    destination = Path(target)
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if mode == "json":
            destination.write_text(
                json.dumps({"entries": list(entries)}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        elif mode == "txt":
            lines = [format_entry(item) for item in entries]
            destination.write_text(
                "\n".join(line for line in lines if line) or "Aucun changement enregistré.",
                encoding="utf-8",
            )
        else:
            with destination.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, delimiter=";")
                writer.writerow(("horodatage", "cle", "ancienne_valeur", "nouvelle_valeur", "source"))
                for item in entries:
                    writer.writerow(
                        (
                            _csv_cell(item.get("timestamp", "")),
                            _csv_cell(item.get("key", "")),
                            _csv_cell(item.get("old_value")),
                            _csv_cell(item.get("new_value")),
                            _csv_cell(item.get("source", "")),
                        )
                    )
        log(f"Historique réglages exporté ({mode}) : {len(entries)} entrée(s).")
        return True, f"{len(entries)} entrée(s) exportée(s) en {mode.upper()}."
    except Exception as exc:
        log(f"Export historique des réglages : {exc}", "WARNING")
        return False, f"Export impossible : {exc}"
