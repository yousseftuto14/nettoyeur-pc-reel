"""Journal local des suggestions acceptées / ignorées (5.9.0).

Fichier distinct : ``%APPDATA%\\The Golden Clean\\suggestion_history.json``.
Il ne contient que des décisions explicites de l'utilisateur prises dans
l'interface : aucune suggestion n'est enregistrée automatiquement, aucun
nettoyage n'est déclenché ici et aucune donnée ne quitte l'appareil.

Écriture atomique sous verrou, validation stricte des entrées, export local
TXT / JSON / CSV (avec neutralisation des formules CSV) et purge manuelle.
"""

from __future__ import annotations

import csv
import json
import threading
from datetime import datetime
from pathlib import Path

from . import config
from .utils import log

HISTORY_FILE: Path = config.SUGGESTION_HISTORY_FILE
MAX_ENTRIES = config.SUGGESTION_HISTORY_LIMIT
FORMAT_VERSION = 1
EVENTS = ("accepted", "ignored")
_LOCK = threading.Lock()
_CSV_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def _clean_text(value, limit: int = 240) -> str:
    """Texte d'affichage borné, sans retour à la ligne ni balise."""
    text = str(value or "").strip()
    return text.replace("\r", " ").replace("\n", " ")[:limit]


def normalize(raw) -> list[dict]:
    """Garde uniquement les entrées conformes, sans jamais en inventer."""
    source = raw.get("entries") if isinstance(raw, dict) else raw
    if not isinstance(source, list):
        return []
    result: list[dict] = []
    for item in source:
        if not isinstance(item, dict) or str(item.get("event", "")) not in EVENTS:
            continue
        task_id = _clean_text(item.get("task_id"), 80)
        if not task_id:
            continue
        result.append(
            {
                "timestamp": _clean_text(item.get("timestamp"), 40),
                "event": str(item["event"]),
                "task_id": task_id,
                "name": _clean_text(item.get("name")),
                "reason": _clean_text(item.get("reason"), 400),
            }
        )
    return result[:MAX_ENTRIES]


def load() -> list[dict]:
    """Retourne les décisions enregistrées ou une liste vide si le fichier est cassé."""
    try:
        if not HISTORY_FILE.exists():
            return []
        return normalize(json.loads(HISTORY_FILE.read_text(encoding="utf-8", errors="replace")))
    except Exception as exc:
        log(f"Lecture historique des suggestions : {exc}", "WARNING")
        return []


def _write(entries: list[dict]) -> None:
    config.ensure_app_dirs()
    temporary = Path(str(HISTORY_FILE) + ".tmp")
    temporary.write_text(
        json.dumps(
            {"version": FORMAT_VERSION, "entries": entries},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    temporary.replace(HISTORY_FILE)


def record(event: str, item: dict) -> list[dict]:
    """Enregistre une décision explicite et retourne l'historique complet."""
    if event not in EVENTS:
        raise ValueError("Événement d'historique inconnu.")
    if not isinstance(item, dict) or not _clean_text(item.get("task_id"), 80):
        raise ValueError("Suggestion invalide : identifiant de tâche absent.")
    entry = {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "event": event,
        "task_id": _clean_text(item.get("task_id"), 80),
        "name": _clean_text(item.get("name")),
        "reason": _clean_text(item.get("reason"), 400),
    }
    with _LOCK:
        entries = load()
        entries.append(entry)
        entries = entries[-MAX_ENTRIES:]
        _write(entries)
    log(
        f"Suggestion {event} : {entry['task_id']} — "
        "décision locale, aucune action automatique.",
        "DEBUG",
    )
    return entries


def accept(item: dict) -> list[dict]:
    """Enregistre une suggestion acceptée (cases cochées par l'utilisateur)."""
    return record("accepted", item)


def ignore(item: dict) -> list[dict]:
    """Enregistre une suggestion ignorée explicitement."""
    return record("ignored", item)


def purge() -> int:
    """Purge manuelle de tout l'historique des suggestions ; retourne le nombre effacé."""
    with _LOCK:
        count = len(load())
        if HISTORY_FILE.exists():
            HISTORY_FILE.unlink()
    log(f"Historique des suggestions purgé manuellement : {count} entrée(s).")
    return count


def event_label(event: str) -> str:
    """Libellé français stable pour l'affichage et les exports."""
    return "acceptée" if event == "accepted" else "ignorée"


def _csv_cell(value) -> str:
    """Neutralise toute tentative d'injection de formule dans un tableur."""
    text = _clean_text(value, 400)
    return "'" + text if text.startswith(_CSV_DANGEROUS) else text


def export(target: str | Path, kind: str) -> Path:
    """Exporte l'historique en TXT, JSON ou CSV dans un fichier local choisi.

    L'écriture est atomique (temporaire puis remplacement). ``kind`` doit être
    ``"txt"``, ``"json"`` ou ``"csv"`` ; toute autre valeur est refusée.
    """
    format_name = str(kind or "").lower()
    if format_name not in ("txt", "json", "csv"):
        raise ValueError("Format d'export inconnu (TXT, JSON ou CSV attendu).")
    destination = Path(target).expanduser()
    if destination.is_symlink():
        raise ValueError("Cible d'export symbolique refusée.")
    entries = load()  # cohérent avec les données réellement présentes
    temporary = destination.with_name(destination.name + ".tmp")
    if format_name == "json":
        payload = json.dumps(
            {"version": FORMAT_VERSION, "entries": entries},
            ensure_ascii=False,
            indent=2,
        )
        temporary.write_text(payload, encoding="utf-8")
    elif format_name == "csv":
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(("date", "décision", "identifiant", "nom", "raison"))
            for item in entries:
                writer.writerow(
                    (
                        _csv_cell(item["timestamp"]),
                        _csv_cell(event_label(item["event"])),
                        _csv_cell(item["task_id"]),
                        _csv_cell(item["name"]),
                        _csv_cell(item["reason"]),
                    )
                )
    else:
        lines = ["Historique local des suggestions — The Golden Clean", ""]
        for item in entries:
            lines.append(
                f"[{item['timestamp']}] Suggestion {event_label(item['event'])} : "
                f"{item['name']} ({item['task_id']}) — {item['reason']}"
            )
        if not entries:
            lines.append("Aucune décision enregistrée.")
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temporary.replace(destination)
    log(f"Historique des suggestions exporté ({format_name.upper()}) : {destination.name}")
    return destination
