"""Notifications Windows sans dépendance externe.

Utilise le NotifyIcon de System.Windows.Forms via PowerShell. Aucun message
n'est affiché en cas d'échec : seul le journal de l'application est annoté.
"""

from __future__ import annotations

from . import permission_log
from .utils import log, run_command

_TITLE_LIMIT = 120
_MESSAGE_LIMIT = 255


def _ps_literal(value: str) -> str:
    """Chaîne littérale PowerShell sûre (guillemets simples doublés)."""
    # Les espaces (y compris retours à la ligne) sont normalisés : le script
    # reste sur une seule ligne et aucun caractère de contrôle n'est injecté.
    text = " ".join(str(value).split())
    return "'" + text.replace("'", "''") + "'"


def notify(title: str, message: str) -> bool:
    """Affiche une bulle Windows. Retourne False et journalise si indisponible."""
    safe_title = _ps_literal(str(title)[:_TITLE_LIMIT] or "The Golden Clean")
    safe_message = _ps_literal(str(message)[:_MESSAGE_LIMIT] or "")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "Add-Type -AssemblyName System.Drawing; "
        "$n = New-Object System.Windows.Forms.NotifyIcon; "
        "$n.Icon = [System.Drawing.SystemIcons]::Information; "
        f"$n.BalloonTipTitle = {safe_title}; "
        f"$n.BalloonTipText = {safe_message}; "
        "$n.Visible = $True; "
        "$n.ShowBalloonTip(5000); "
        "Start-Sleep -Milliseconds 2200; "
        "$n.Dispose()"
    )
    try:
        ok, output = run_command(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            timeout=12,
        )
    except Exception as exc:
        ok, output = False, str(exc)
    if not ok:
        # Fallback silencieux : aucune fenêtre d'erreur pour l'utilisateur.
        log(f"Notification indisponible : {' '.join(str(output).split())[:200]}", "WARNING")
        permission_log.record(
            permission_log.EVENT_NOTIFICATION, "Notification Windows demandée",
            str(title)[:_TITLE_LIMIT], permission_log.STATUS_UNAVAILABLE,
        )
        return False
    log(f"Notification envoyée : {str(title)[:_TITLE_LIMIT]}")
    permission_log.record(
        permission_log.EVENT_NOTIFICATION, "Notification Windows envoyée",
        str(title)[:_TITLE_LIMIT],
    )
    return True
