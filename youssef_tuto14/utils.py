"""Fonctions utilitaires : élévation, logs, formatage, sécurité des chemins."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import config


def is_admin() -> bool:
    """True si le processus tourne avec les droits administrateur."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def request_admin() -> None:
    """Relance l'application avec élévation (UAC) puis quitte l'instance actuelle."""
    if is_admin():
        return
    try:
        ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            sys.executable,
            " ".join(f'"{arg}"' for arg in sys.argv),
            None,
            1,
        )
    except Exception:
        pass
    sys.exit(0)


def log(message: str, level: str = "INFO") -> None:
    """Écrit un message dans le fichier journal de l'application."""
    try:
        config.ensure_app_dirs()
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with config.LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(f"[{stamp}] [{level}] {message}\n")
    except Exception:
        pass


def read_log(limit: int = 400) -> str:
    """Retourne les dernières lignes du journal."""
    try:
        if not config.LOG_FILE.exists():
            return "Aucune entrée pour le moment."
        lines = config.LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-limit:]) or "Aucune entrée pour le moment."
    except Exception as exc:
        return f"Impossible de lire le journal : {exc}"


def format_size(num_bytes: float) -> str:
    """Formatte une taille en octets vers une chaîne lisible."""
    try:
        value = float(num_bytes)
    except (TypeError, ValueError):
        return "0 Mo"
    for unit in ("o", "Ko", "Mo", "Go", "To"):
        if abs(value) < 1024.0:
            if unit == "o":
                return f"{int(value)} {unit}"
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{value:.2f} Po"


def format_duration(seconds: float) -> str:
    """Formatte une durée en secondes."""
    seconds = max(0, int(seconds))
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def uptime() -> str:
    """Temps depuis le démarrage de Windows."""
    try:
        import psutil

        return format_duration(
            (datetime.now() - datetime.fromtimestamp(psutil.boot_time())).total_seconds()
        )
    except Exception:
        return "—"


def is_path_safe(path: str | Path) -> bool:
    """Vérifie qu'un chemin ne contient aucun fragment interdit.

    C'est la garde-fou principale : même si une tâche de nettoyage est mal
    configurée, elle ne pourra jamais toucher à un dossier système.
    """
    normalized = str(path).lower().replace("/", "\\")
    return not any(part in normalized for part in config.FORBIDDEN_PATH_PARTS)


def run_command(command: list[str], timeout: int = 30) -> tuple[bool, str]:
    """Exécute une commande sans fenêtre console. Retourne (succès, sortie)."""
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        output = (completed.stdout or completed.stderr or "").strip()
        return completed.returncode == 0, output
    except Exception as exc:
        return False, str(exc)


def expand(path: str) -> Path:
    """Étend les variables d'environnement et retourne un Path."""
    return Path(os.path.expandvars(path))


def open_in_explorer(path: str | Path) -> None:
    """Ouvre un dossier dans l'Explorateur Windows."""
    try:
        os.startfile(str(path))  # type: ignore[attr-defined]
    except Exception as exc:
        log(f"Ouverture Explorer impossible : {exc}", "WARNING")


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")
