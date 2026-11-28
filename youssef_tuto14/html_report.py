"""Génération d'un rapport HTML local et autonome.

Toutes les valeurs affichées proviennent de données réellement présentes sur
le PC (journal métier, historique, profils, configuration, monitoring,
benchmark éventuel). Aucun script, aucune ressource réseau et aucune valeur
inventée : le fichier contient uniquement du HTML et du CSS intégrés. Tout
contenu texte passe par ``html.escape`` avant insertion.
"""

from __future__ import annotations

import html
import platform
from datetime import datetime
from pathlib import Path

import psutil

from . import (
    clean_history, clean_profiles, cleaner, config, monitor, protection,
    startup, updater, utils,
)
from .utils import log
from .version import VERSION

MAX_TABLE_ROWS = 200


def _esc(value) -> str:
    """Échappe toute valeur avant insertion dans le document."""
    return html.escape(str(value if value is not None else ""), quote=True)


def _table(headers: list[str], rows: list[list]) -> str:
    head = "".join(f"<th>{_esc(item)}</th>" for item in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{_esc(cell)}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return (
        "<table><thead><tr>" + head + "</tr></thead><tbody>" + body + "</tbody></table>"
    )


def _section(title: str, content: str) -> str:
    return f"<section><h2>{_esc(title)}</h2>{content}</section>"


def _palette() -> dict:
    """Palette courante (identique au thème de l'application), avec repli sûr."""
    try:
        from . import theme
        return theme.palette_for()
    except Exception:
        return dict(config.COLORS)


def _system_rows(snapshot: dict | None) -> list[list]:
    available = bool(snapshot and snapshot.get("time"))
    rows: list[list] = [
        ["Version de Windows", platform.platform()],
        ["Coeurs CPU logiques", psutil.cpu_count()],
        ["Mémoire totale (réelle)", utils.format_size(psutil.virtual_memory().total)],
    ]
    if available:
        rows.extend(
            [
                ["Instantané pris à", snapshot.get("time", "")],
                ["CPU", f"{snapshot.get('cpu', 0):.1f} %"],
                ["RAM", f"{snapshot.get('ram', 0):.1f} % "
                        f"({utils.format_size(snapshot.get('ram_used', 0))} / "
                        f"{utils.format_size(snapshot.get('ram_total', 0))})"],
                ["Disque C:", f"{snapshot.get('disk', 0):.1f} % occupé, "
                              f"{utils.format_size(snapshot.get('disk_free', 0))} libres"],
                ["Processus actifs", snapshot.get("process_count", 0)],
                ["Réseau", f"↓ {utils.format_size(snapshot.get('net_down', 0))}/s · "
                           f"↑ {utils.format_size(snapshot.get('net_up', 0))}/s"],
                ["GPU", snapshot.get("gpu_name", "")],
                ["Uptime", snapshot.get("uptime", "")],
            ]
        )
    else:
        rows.append(
            ["Instantané du monitoring", "non disponible (service de monitoring arrêté)"]
        )
    return rows


def _cleaning_rows() -> tuple[list[list], dict]:
    stats = clean_history.stats_30_days()
    total = clean_history.total_freed()
    summary = [
        ["Total libéré (historique complet)", utils.format_size(total)],
        ["Fenêtre statistique", f"{stats['days']} jours"],
        ["Espace libéré sur la fenêtre", utils.format_size(stats["total_freed"])],
        ["Opérations enregistrées", stats["operations"]],
        ["Éléments supprimés", stats["deleted_count"]],
        ["Jours actifs", stats["active_days"]],
    ]
    return summary, stats


def _profile_rows() -> list[list]:
    names = {task.id: task.name for task in cleaner.get_tasks()}
    return [
        [
            profile.get("name", ""),
            ", ".join(names.get(str(item), str(item)) for item in profile.get("task_ids", [])),
        ]
        for profile in clean_profiles.list_profiles()
    ]


def _security_rows() -> list[list]:
    return [
        ["Chemins jamais nettoyés", ", ".join(config.FORBIDDEN_PATH_PARTS)],
        ["Mots-clés de démarrage protégés", ", ".join(config.PROTECTED_STARTUP_KEYWORDS)],
        [
            "Processus critiques protégés",
            f"{len(config.PROTECTED_PROCESS_NAMES)} noms (config.PROTECTED_PROCESS_NAMES)",
        ],
        [
            "Périmètre de nettoyage",
            f"{len(cleaner.get_tasks())} tâches, uniquement des caches connus (whitelist) "
            "et garde-fou utils.is_path_safe ; fichiers verrouillés ignorés.",
        ],
        [
            "Sécurité Windows",
            "Aucune commande ne désactive Defender, un antivirus ou le pare-feu.",
        ],
        [
            "Démarrage réversible",
            f"Registre : {startup.BACKUP_KEY} ; raccourcis : "
            f"{config.BACKUP_DIR / 'startup'}. Restauration depuis l'onglet DÉMARRAGE.",
        ],
        [
            "Suppression réversible",
            "Doublons et fichiers choisis dans STOCKAGE : Corbeille Windows. "
            "Tâche Corbeille désactivée par défaut.",
        ],
        ["Journalisation", str(config.LOG_FILE)],
        [
            "Mises à jour",
            "GitHub Releases en HTTPS uniquement, vérification de la taille et du "
            "SHA-256 avant installation, aucune installation sans accord.",
        ],
        [
            "Exports de réglages",
            "Enveloppe HMAC-SHA256 avec clé locale non exportée ; import non signé "
            "soumis à confirmation explicite.",
        ],
    ]


def _update_rows() -> list[list]:
    return [
        ["Version installée", VERSION],
        ["Dépôt des releases", config.GITHUB_REPO],
        [
            "État de la vérification",
            "Ce rapport est généré localement et ne contacte aucun serveur. "
            "Utilise « Vérifier les mises à jour » dans À propos pour un contrôle HTTPS.",
        ],
        [
            "Installateurs téléchargés",
            ", ".join(
                sorted(item.name for item in updater.UPDATE_DIR.glob("*.exe"))
            ) or "aucun",
        ],
    ]


def _benchmark_table(results: list[dict]) -> str:
    if not results:
        return "<p>Aucun benchmark inclus dans ce rapport.</p>"
    rows = [
        ["Test", "Paramètres", "Durée (s)", "Débit / valeur", "Détail"]
    ]
    for item in results[:MAX_TABLE_ROWS]:
        test = item.get("test", "")
        if test in ("write", "read"):
            params = f"{item.get('size_mb', '')} Mo — {item.get('bytes', '')} octets"
            rate = f"{item.get('mb_per_second', '')} Mo/s"
            detail = ""
        elif test == "cpu":
            params = f"{item.get('iterations', '')} itérations entières"
            rate = f"{item.get('iterations_per_second', '')} itérations/s"
            detail = f"checksum {item.get('checksum', '')}"
        elif test == "memory":
            params = "psutil.virtual_memory() / swap_memory()"
            rate = f"{item.get('used_percent', '')} % utilisés"
            detail = (
                f"total {item.get('total_bytes', '')} octets · "
                f"disponible {item.get('available_bytes', '')} octets · "
                f"swap {item.get('swap_total_bytes', '')} octets"
            )
        else:
            params = ""
            rate = ""
            detail = str(item.get("detail", ""))
        rows.append([test, params, item.get("seconds", ""), rate, detail])
    return _table(rows[0], rows[1:])


def build_report(snapshot: dict | None = None, benchmark_results=None) -> str:
    """Construit le document HTML complet (sans script ni ressource externe)."""
    palette = _palette()
    if snapshot is None:
        try:
            snapshot = monitor.MonitorService().snapshot()
        except Exception:
            snapshot = None
    snapshot = snapshot if isinstance(snapshot, dict) else None

    totals, stats = _cleaning_rows()
    profiles = _profile_rows()
    protected = sorted(protection.load_whitelist())
    daily = [[row["date"], row["freed_bytes"], row["operations"]] for row in stats["by_day"]]
    categories = [
        [row["category"], row["freed_bytes"], row["operations"]]
        for row in stats["by_category"]
    ]
    benchmark_html = _benchmark_table(list(benchmark_results or []))

    css = f"""
    :root {{ color-scheme: light; }}
    body {{ margin:0; padding:32px; background:{_esc(palette.get('bg', '#FFFFFF'))};
      color:{_esc(palette.get('text', '#222222'))};
      font-family:'Segoe UI',Arial,sans-serif; line-height:1.5; }}
    main {{ max-width:1100px; margin:auto; }}
    h1 {{ color:{_esc(palette.get('accent', '#B78000'))}; margin-bottom:4px; }}
    h2 {{ color:{_esc(palette.get('accent', '#B78000'))}; font-size:19px;
      border-bottom:1px solid {_esc(palette.get('border', '#CCCCCC'))};
      padding-bottom:6px; margin-top:32px; }}
    section {{ background:{_esc(palette.get('panel', '#FFFFFF'))};
      border:1px solid {_esc(palette.get('border', '#CCCCCC'))};
      border-radius:14px; padding:18px 22px; margin-top:16px; }}
    table {{ width:100%; border-collapse:collapse; font-size:14px; }}
    th {{ text-align:left; color:{_esc(palette.get('text_muted', '#666666'))};
      font-size:12px; text-transform:uppercase; border-bottom:1px solid
      {_esc(palette.get('border', '#CCCCCC'))}; padding:8px 6px; }}
    td {{ padding:8px 6px; border-bottom:1px solid
      {_esc(palette.get('border', '#CCCCCC'))}; vertical-align:top;
      overflow-wrap:anywhere; }}
    tr:last-child td {{ border-bottom:none; }}
    p, li {{ color:{_esc(palette.get('text_muted', '#666666'))}; }}
    .meta {{ color:{_esc(palette.get('text_muted', '#666666'))}; font-size:13px; }}
    .footer {{ margin-top:28px; text-align:center; color:
      {_esc(palette.get('text_muted', '#666666'))}; font-size:12px; }}
    """

    parts = [
        "<!DOCTYPE html>",
        '<html lang="fr"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>Rapport The Golden Clean — {_esc(VERSION)}</title>",
        f"<style>{css}</style></head><body><main>",
        f"<h1>The Golden Clean — rapport local</h1>",
        f'<p class="meta">Généré le {_esc(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))} '
        f"· version {_esc(VERSION)} · fichier autonome, aucun appel réseau.</p>",
        _section("Résumé système", _table(["Propriété", "Valeur"], _system_rows(snapshot))),
        _section("Nettoyage — totaux et statistiques 30 jours", _table(["Mesure", "Valeur"], totals)),
    ]
    if daily:
        parts.append(
            _section(
                "Activité par jour (données réelles)",
                _table(["Date", "Octets libérés", "Opérations"], daily[:MAX_TABLE_ROWS]),
            )
        )
    if categories:
        parts.append(
            _section(
                "Ventilation par catégorie",
                _table(["Catégorie", "Octets libérés", "Opérations"], categories[:MAX_TABLE_ROWS]),
            )
        )
    parts.append(
        _section(
            "Profils de nettoyage",
            _table(["Profil", "Tâches enregistrées"], profiles[:MAX_TABLE_ROWS])
            if profiles else "<p>Aucun profil enregistré.</p>",
        )
    )
    parts.append(
        _section(
            "Applications protégées",
            _table(["Nom"], [[name] for name in protected[:MAX_TABLE_ROWS]])
            if protected else "<p>Aucune application protégée enregistrée.</p>",
        )
    )
    parts.append(_section("Règles de sécurité et réversibilité", _table(["Règle", "Détail"], _security_rows())))
    parts.append(_section("Mises à jour et version", _table(["Propriété", "Valeur"], _update_rows())))
    parts.append(_section("Benchmark (données mesurées)", benchmark_html))
    parts.append(
        '<p class="footer">FLUIDE. PROPRE. SÉCURISÉ. — YOUSSEF</p>'
        "</main></body></html>"
    )
    return "\n".join(parts)


def write_report(
    target: str | Path,
    snapshot: dict | None = None,
    benchmark_results=None,
) -> dict:
    """Écrit le rapport de façon atomique dans ``target`` (fichier local)."""
    destination = Path(target)
    content = build_report(snapshot=snapshot, benchmark_results=benchmark_results)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(str(destination) + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(destination)
    log(f"Rapport HTML local généré : {destination} ({len(content.encode('utf-8'))} octets).")
    return {
        "ok": True,
        "target": str(destination),
        "bytes": len(content.encode("utf-8")),
    }
