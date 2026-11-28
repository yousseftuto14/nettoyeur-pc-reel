"""Export / import des préférences utilisateur.

Périmètre volontairement limité à cinq fichiers : settings.json,
profiles.json, protected_apps.json, widgets.json et task_labels.json (5.8.0).
Le journal, les backups, l'historique de nettoyage et tout secret éventuel ne
sont jamais exportés.

L'import valide strictement la structure, sauvegarde les fichiers actuels dans
%APPDATA%\\The Golden Clean\\backups, puis écrit de façon atomique en fusionnant
les clés inconnues au lieu de les supprimer.

Les exports récents sont enveloppés avec une signature HMAC-SHA256 dont la clé
reste locale (voir export_signature.py). Un export ancien ou falsifié n'est
importé qu'après confirmation explicite de l'utilisateur.
"""

from __future__ import annotations

import json
import math
import threading
from datetime import datetime
from pathlib import Path

from . import config, export_signature, settings_history
from .utils import log

FORMAT_ID = "the-golden-clean-preferences"
FORMAT_VERSION = 1
MAX_FILE_BYTES = 256 * 1024
MAX_TOTAL_BYTES = 1024 * 1024
MAX_ITEMS = 500
MAX_STRING_CHARS = 512
MAX_NESTED_ITEMS = 40

# clé logique -> (chemin réel, type JSON attendu)
FILES: dict[str, tuple[Path, type]] = {
    "settings.json": (config.SETTINGS_FILE, dict),
    "profiles.json": (config.PROFILES_FILE, list),
    "protected_apps.json": (config.WHITELIST_FILE, list),
    "widgets.json": (config.WIDGETS_FILE, list),
    "task_labels.json": (config.TASK_LABELS_FILE, dict),
}

_LOCK = threading.Lock()


class UnsignedExportError(ValueError):
    """Export non signé ou signature invalide : confirmation explicite requise."""


def _atomic_write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(str(path) + ".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(path)


def _read_json(path: Path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8", errors="replace"))


def _check_scalar(value, key: str) -> None:
    if value is None or isinstance(value, (bool, str, int)):
        if isinstance(value, str) and len(value) > MAX_STRING_CHARS:
            raise ValueError(f"Chaîne trop longue pour « {key} » ({MAX_STRING_CHARS} max).")
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Nombre invalide pour « {key} ».")
        return
    raise ValueError(f"Type non autorisé pour « {key} » : {type(value).__name__}.")


def _check_mapping(value: dict, prefix: str, depth: int = 0) -> None:
    # Les étiquettes 5.8.0 peuvent contenir 34 tâches + 9 catégories + version.
    limit = 80 if prefix == "task_labels.json" else MAX_NESTED_ITEMS
    if len(value) > limit:
        raise ValueError(f"Trop d'entrées dans « {prefix} » ({limit} max).")
    if depth > 3:
        raise ValueError(f"Imbrication trop profonde dans « {prefix} ».")
    for key, item in value.items():
        name = f"{prefix}.{key}"
        if not isinstance(key, str) or len(key) > MAX_STRING_CHARS:
            raise ValueError(f"Clé invalide dans « {prefix} ».")
        if isinstance(item, dict):
            _check_mapping(item, name, depth + 1)
        elif isinstance(item, list):
            _check_list(item, name, depth + 1)
        else:
            _check_scalar(item, name)


def _check_list(value: list, prefix: str, depth: int = 0) -> None:
    if len(value) > MAX_ITEMS:
        raise ValueError(f"Trop d'éléments dans « {prefix} » ({MAX_ITEMS} max).")
    if depth > 3:
        raise ValueError(f"Imbrication trop profonde dans « {prefix} ».")
    for item in value:
        if isinstance(item, dict):
            _check_mapping(item, prefix, depth + 1)
        elif isinstance(item, list):
            _check_list(item, prefix, depth + 1)
        else:
            _check_scalar(item, prefix)


def validate_payload(data) -> list[str]:
    """Valide un export et retourne la liste des fichiers présents, triée.

    Lève ``ValueError`` avec un message lisible si la structure, les types ou
    les tailles ne sont pas conformes.
    """
    if not isinstance(data, dict):
        raise ValueError("Le fichier doit contenir un objet JSON.")
    if data.get("format") != FORMAT_ID:
        raise ValueError("Format de fichier inconnu (pas un export The Golden Clean).")
    if data.get("version") != FORMAT_VERSION:
        raise ValueError(f"Version d'export non prise en charge : {data.get('version')!r}.")
    files = data.get("files")
    if not isinstance(files, dict):
        raise ValueError("Section « files » absente ou invalide.")
    unknown = sorted(set(files) - set(FILES))
    if unknown:
        raise ValueError(f"Fichiers non autorisés dans l'export : {', '.join(unknown)}.")
    if not files:
        raise ValueError("L'export ne contient aucune préférence.")
    total = 0
    for key, value in files.items():
        path, expected = FILES[key]
        if not isinstance(value, expected):
            raise ValueError(
                f"{key} doit être un {'objet' if expected is dict else 'tableau'} JSON."
            )
        try:
            size = len(json.dumps(value, ensure_ascii=False).encode("utf-8"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} n'est pas sérialisable : {exc}") from exc
        if size > MAX_FILE_BYTES:
            raise ValueError(f"{key} dépasse la taille maximale ({MAX_FILE_BYTES // 1024} Ko).")
        total += size
        if isinstance(value, dict):
            _check_mapping(value, key)
        else:
            _check_list(value, key)
    if total > MAX_TOTAL_BYTES:
        raise ValueError("L'export dépasse la taille globale maximale (1 Mo).")
    return sorted(files)


def describe_export(source: str | Path) -> dict:
    """Lit et valide un export sans rien écrire ; retourne son résumé.

    Le résumé contient l'état de la signature HMAC locale : ``valid`` pour un
    export signé intact, sinon ``reason`` explique pourquoi une confirmation
    supplémentaire sera demandée avant import.
    """
    path = Path(source)
    if not path.is_file():
        raise ValueError("Fichier introuvable.")
    if path.stat().st_size > MAX_TOTAL_BYTES * 2:
        raise ValueError("Fichier d'import trop volumineux.")
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Fichier JSON illisible : {exc}") from exc
    payload, signature = export_signature.inspect(data)
    if payload is None:
        raise ValueError(f"Export illisible : {signature['reason']}.")
    names = validate_payload(payload)
    return {
        "files": names,
        "bytes": path.stat().st_size,
        "source": str(path),
        "signature": signature,
    }


def export_preferences(target: str | Path) -> dict:
    """Exporte les préférences présentes vers ``target`` (écriture atomique)."""
    destination = Path(target)
    payload = {
        "format": FORMAT_ID,
        "version": FORMAT_VERSION,
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "files": {},
    }
    for key, (path, _expected) in FILES.items():
        if not path.exists():
            continue
        try:
            value = _read_json(path)
        except Exception as exc:
            log(f"Export préférences : {key} ignoré ({exc})", "WARNING")
            continue
        if isinstance(value, _expected):
            payload["files"][key] = value
    # La clé HMAC reste locale : seul le payload est enveloppé et exporté.
    _atomic_write(destination, export_signature.sign_payload(payload))
    names = sorted(payload["files"])
    log(f"Préférences exportées et signées : {', '.join(names) or 'aucun fichier'}.")
    return {"ok": True, "target": str(destination), "files": names, "signed": True}


def _merge(key: str, current, incoming):
    """Fusionne en préservant les clés inconnues déjà présentes localement."""
    _path, expected = FILES[key]
    if expected is dict:
        merged = dict(current) if isinstance(current, dict) else {}
        merged.update(incoming)
        return merged
    existing = current if isinstance(current, list) else []
    if key == "profiles.json":
        merged: dict[str, dict] = {}
        for item in existing:
            if isinstance(item, dict):
                merged[str(item.get("name", "")).strip().casefold()] = dict(item)
        for item in incoming:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip().casefold()
            if name:
                merged[name] = {**merged.get(name, {}), **item}
        return list(merged.values())
    if key == "protected_apps.json":
        names = {
            str(item).strip().lower() for item in existing if isinstance(item, str)
        }
        names.update(
            str(item).strip().lower() for item in incoming if isinstance(item, str)
        )
        return sorted(name for name in names if name)
    if key == "widgets.json":
        merged_widgets: dict[str, dict] = {}
        counter = 0
        for item in existing:
            if not isinstance(item, dict):
                continue
            widget_id = str(item.get("id") or f"local-{counter}")
            counter += 1
            merged_widgets[widget_id] = dict(item)
        for item in incoming:
            if not isinstance(item, dict):
                continue
            widget_id = str(item.get("id") or f"imported-{len(merged_widgets)}")
            merged_widgets[widget_id] = {**merged_widgets.get(widget_id, {}), **item}
        return list(merged_widgets.values())
    return list(incoming)


def import_preferences(source: str | Path, allow_unsigned: bool = False) -> dict:
    """Importe un export validé après sauvegarde des fichiers courants.

    La confirmation explicite est demandée par l'interface avant cet appel.
    Un export dont la signature est absente ou invalide est refusé, sauf si
    ``allow_unsigned=True`` (confirmation « importer quand même » de l'UI).
    Retourne ``{"ok": True, "files": [...], "backup_dir": ..., "backups": [...]}``.
    Lève ``ValueError`` si la validation échoue, ``UnsignedExportError`` si la
    signature doit encore être confirmée.
    """
    summary = describe_export(source)
    signature = summary["signature"]
    if not signature["valid"] and not allow_unsigned:
        raise UnsignedExportError(
            f"Signature non vérifiée : {signature['reason']}. "
            "Import refusé sauf confirmation explicite « importer quand même »."
        )
    if not signature["valid"]:
        log(
            f"Import préférences NON SIGNÉ/VÉRIFIÉ accepté après confirmation "
            f"({signature['reason']}).", "WARNING"
        )
    data = json.loads(Path(source).read_text(encoding="utf-8", errors="replace"))
    payload, _state = export_signature.inspect(data)
    if payload is None:
        raise ValueError("Charge utile d'import illisible.")
    names = validate_payload(payload)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = config.BACKUP_DIR / "preferences" / stamp
    backups: list[str] = []
    with _LOCK:
        settings_before = settings_history.read_json_file(config.SETTINGS_FILE)
        for key in names:
            path, _expected = FILES[key]
            if path.exists():
                backup_dir.mkdir(parents=True, exist_ok=True)
                backup = backup_dir / key
                backup.write_bytes(path.read_bytes())
                backups.append(str(backup))
            try:
                current = _read_json(path)
            except Exception as exc:
                log(f"Import préférences : lecture de {key} impossible ({exc})", "WARNING")
                current = None
            _atomic_write(path, _merge(key, current, payload["files"][key]))
        try:
            settings_history.record_snapshots(
                settings_before,
                settings_history.read_json_file(config.SETTINGS_FILE),
                "import préférences",
            )
        except Exception as exc:
            log(f"Historique réglages (import) : {exc}", "WARNING")
    log(
        f"Préférences importées : {', '.join(names)} ; "
        f"sauvegarde dans {backup_dir}."
    )
    return {
        "ok": True,
        "files": names,
        "backup_dir": str(backup_dir),
        "backups": backups,
        "bytes": summary["bytes"],
        "signature_valid": bool(signature["valid"]),
    }
