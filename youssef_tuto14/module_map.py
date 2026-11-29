"""Carte des modules de nettoyage (5.9.0).

Affiche exactement les ``cleaner.get_tasks()`` : aucun identifiant n'est créé,
renommé ou modifié. Chaque entrée combine uniquement des états réellement
observés : favori (``favorite_tasks.json``), étiquette (``task_labels.json``),
case cochée dans l'interface et dernière exécution lue dans le journal local
ou ``clean_history.json``. Sans donnée, le statut reste explicitement inconnu.
"""

from __future__ import annotations

from . import cleaner, clean_history, config, favorites, task_labels
from .utils import log


def _log_lines() -> list[tuple[str, str, str]]:
    """Lignes réelles du journal : (horodatage, niveau, message)."""
    try:
        if not config.LOG_FILE.exists():
            return []
        rows: list[tuple[str, str, str]] = []
        for line in config.LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.startswith("[") or "]" not in line:
                continue
            end = line.find("]")
            stamp = line[1:end].strip()
            rest = line[end + 1:].strip()
            level = ""
            if rest.startswith("[") and "]" in rest:
                other = rest.find("]")
                level = rest[1:other].strip()
                rest = rest[other + 1:].strip()
            rows.append((stamp, level, rest))
        return rows
    except OSError as exc:
        log(f"Carte des modules : lecture du journal impossible ({exc})", "WARNING")
        return []


def last_runs() -> dict[str, dict]:
    """Dernier résultat lisible par tâche, construit depuis le journal réel."""
    names = {task.name: task.id for task in cleaner.get_tasks()}
    result: dict[str, dict] = {}
    pending: dict[str, dict] = {}
    for stamp, _level, message in _log_lines():
        for name, task_id in names.items():
            prefix = f"Début nettoyage : {name}"
            finish = f"Fin nettoyage : {name}"
            if message == prefix:
                pending[task_id] = {"timestamp": stamp, "status": "en cours", "errors": []}
            elif message == finish:
                run = pending.pop(task_id, None)
                # Sans « Début » lu dans le journal, on ne prétend pas savoir
                # si la tâche a réussi : le statut reste explicitement inconnu.
                if run is None:
                    result[task_id] = {"timestamp": stamp, "status": "non précisé"}
                else:
                    status = "échec" if run["errors"] else "succès"
                    result[task_id] = {"timestamp": run["timestamp"], "status": status}
            elif task_id in pending and (
                "échec" in message.casefold()
                or "refus sécurisé" in message.casefold()
                or "arrêt d'urgence" in message.casefold()
            ):
                pending[task_id]["errors"].append(message)
    for task_id, run in pending.items():
        result.setdefault(
            task_id,
            {
                "timestamp": run["timestamp"],
                "status": "interrompu" if run["errors"] else "non terminé",
            },
        )
    for entry in clean_history.load():
        source = str(entry.get("source", ""))
        if not source.startswith("tache:"):
            continue
        task_id = source.split(":", 1)[1]
        previous = result.get(task_id)
        if previous is None or str(entry.get("timestamp", "")) > previous["timestamp"]:
            result[task_id] = {
                "timestamp": str(entry.get("timestamp", "")),
                "status": previous["status"] if previous else "non précisé",
            }
    return result


def build(checked: dict[str, bool] | None = None) -> list[dict]:
    """Une carte par tâche réelle, avec l'état observé correspondant."""
    tasks = cleaner.get_tasks()
    known_ids = [task.id for task in tasks]
    categories = list(dict.fromkeys(task.category for task in tasks))
    favorites_ids = set(favorites.load(known_ids))
    labels = task_labels.load(known_ids, categories)
    runs = last_runs()
    rows: list[dict] = []
    for task in tasks:
        label = labels.get(task.id, {})
        category_label = labels.get(task_labels.key_for_category(task.category), {})
        is_checked = (
            bool(checked[task.id])
            if checked is not None and task.id in checked
            else bool(task.enabled_by_default)
        )
        run = runs.get(task.id, {})
        rows.append(
            {
                "id": task.id,  # identifiant technique inchangé
                "name": label.get("name") or task.name,
                "original_name": task.name,
                "category": category_label.get("name") or task.category,
                "original_category": task.category,
                "description": task.description,
                "icon": task.icon,
                "favorite": task.id in favorites_ids,
                "custom_label": bool(label.get("name") or label.get("color")),
                "label_color": label.get("color") or "",
                "checked": is_checked,
                "requires_admin": bool(task.requires_admin),
                "caution": bool(task.caution),
                "last_run": str(run.get("timestamp", "") or "aucune exécution enregistrée"),
                "last_status": str(run.get("status", "inconnu") or "inconnu"),
            }
        )
    return rows


def filter_rows(rows: list[dict], query: str = "", mode: str = "Tous") -> list[dict]:
    """Recherche insensible à la casse + filtre simple, sans modifier les lignes."""
    text = str(query or "").strip().casefold()
    selected = str(mode or "Tous")
    result: list[dict] = []
    for row in rows:
        if selected == "Favoris" and not row["favorite"]:
            continue
        if selected == "Activées" and not row["checked"]:
            continue
        if selected == "Désactivées" and row["checked"]:
            continue
        if selected == "Étiquetées" and not row["custom_label"]:
            continue
        if text and not any(
            text in str(row.get(key, "")).casefold()
            for key in ("id", "name", "original_name", "category", "description")
        ):
            continue
        result.append(row)
    return result


def detail_text(row: dict) -> str:
    """Détail factuel d'une carte : uniquement les champs réellement connus."""
    return "\n".join(
        (
            f"IDENTIFIANT TECHNIQUE : {row['id']}",
            f"NOM D'ORIGINE : {row['original_name']}",
            f"CATÉGORIE : {row['category']} (d'origine : {row['original_category']})",
            f"FAVORI : {'oui' if row['favorite'] else 'non'}",
            f"ÉTIQUETTE PERSONNALISÉE : {'oui' if row['custom_label'] else 'non'}",
            f"CASE COCHÉE : {'oui' if row['checked'] else 'non'}",
            f"ADMIN REQUIS : {'oui' if row['requires_admin'] else 'non'}",
            f"PRÉCAUTION : {'oui' if row['caution'] else 'non'}",
            f"DERNIÈRE EXÉCUTION : {row['last_run']}",
            f"STATUT JOURNAL : {row['last_status']}",
            "",
            row["description"],
        )
    )
