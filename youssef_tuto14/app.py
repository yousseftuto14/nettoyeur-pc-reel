"""The Golden Clean v3 — interface hautes performances, dessinée sur mesure."""

from __future__ import annotations

import calendar
import csv
import hashlib
import http.client
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tkinter as tk
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox
from types import SimpleNamespace

import customtkinter as ctk

from . import (
    benchmark, cleaner, clean_history, clean_profiles, compact, config, desktop_widgets,
    dyslexia, duplicates, emergency, favorites, file_filters, folder_compare,
    global_search, html_report, i18n, lan_sync, module_map, monitor, notifications,
    offline, permission_log, preferences_io, processes, protection, recycle_bin,
    release_signing, session_timer, settings, settings_history, settings_repair,
    sound, startup, storage, suggestions, suggestion_history, task_labels, theme,
    tree_browser, updater, usb_scan, utils, version_history, voice,
)
from .config import COLORS
from . import modernui
from .modernui import (
    FolderTreemap, FreedChart, FreedDonut, HourlyBars, ModernList,
    NetworkCard, StatCard, schedule_paint, shade, tint,
)
from .i18n import anchor as rtl_anchor, attach_tooltip, justify as rtl_justify, tr
from .utils import log
from .version import APP_TAGLINE, AUTHOR, VERSION

# Polices de base : les constantes module sont recalculées via theme.scaled_font
# à chaque reconstruction (1.0 / 1.15 / 1.30) avant la création des widgets.
_FONT_BASE = {
    "FONT_TITLE": ("Segoe UI", 25, "bold"),
    "FONT_H2": ("Segoe UI", 17, "bold"),
    "FONT_H3": ("Segoe UI", 13, "bold"),
    "FONT_BODY": ("Segoe UI", 12),
    "FONT_SMALL": ("Segoe UI", 10),
    "FONT_MONO": ("Cascadia Mono", 11),
    "FONT_BUTTON": ("Segoe UI", 12, "bold"),
    "FONT_BRAND": ("Segoe UI", 16, "bold"),
    "FONT_HERO_UI": ("Segoe UI", 24, "bold"),
    "FONT_LOGO": ("Cascadia Mono", 19, "bold"),
    "FONT_CAPS": ("Cascadia Mono", 10),
    "FONT_MONO_MID": ("Cascadia Mono", 12),
    "FONT_TINY_MONO": ("Cascadia Mono", 9),
    "FONT_HERO": ("Cascadia Mono", 42, "bold"),
}


def _refresh_font_constants() -> None:
    """Met à jour les polices courantes selon le facteur persistant."""
    globals().update(
        {name: theme.scaled_font(base) for name, base in _FONT_BASE.items()}
    )
    modernui.refresh_fonts()


_refresh_font_constants()


def _asset_path(relative: str) -> Path:
    """Chemin vers une ressource embarquée (PyInstaller) ou source (développement)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


NAV = [
    ("monitoring", "01", "MONITORING"),
    ("processes", "02", "PROCESSUS"),
    ("cleaning", "03", "NETTOYAGE"),
    ("startup", "04", "DÉMARRAGE"),
    ("storage", "05", "STOCKAGE"),
    ("widgets", "06", "WIDGETS BUREAU"),
    ("tools", "07", "OUTILS"),
    ("statistics", "08", "STATISTIQUES"),
    ("log", "09", "JOURNAL"),
    ("about", "10", "À PROPOS"),
    ("dev", "11", "CONSOLE DEV"),
    ("tree", "12", "ARBORESCENCE"),
]

# Rôles de couleur (et non valeurs figées) : la palette peut basculer en sombre.
CATEGORY_ROLES = {
    "Quotidien": "accent",
    "Performance": "green",
    "Réseau": "info",
    "Confidentialité": "pink",
    "Navigateurs": "orange",
    "Windows": "accent",
    "Graphiques": "purple",
    "Développeur": "green",
    "Applications": "orange",
}


def security_summary() -> str:
    """Texte factuel du panneau Sécurité, dérivé du code réellement exécuté."""
    forbidden = ", ".join(config.FORBIDDEN_PATH_PARTS)
    startup_keywords = ", ".join(
        keyword for keyword in config.PROTECTED_STARTUP_KEYWORDS[:12]
    )
    return "\n".join(
        [
            "PÉRIMÈTRE — PANNEAU EN LECTURE SEULE",
            "",
            "CHEMINS JAMAIS NETTOYÉS",
            f"Fragments interdits (utils.is_path_safe) : {forbidden}.",
            "Cela couvre notamment System32, SysWOW64 et WinSxS.",
            "",
            "SÉCURITÉ WINDOWS — INTACTE",
            "Aucune commande ne désactive Windows Defender, un antivirus ou le pare-feu.",
            f"Entrées de démarrage verrouillées si leur nom contient : {startup_keywords}, …",
            f"{len(config.PROTECTED_PROCESS_NAMES)} noms de processus critiques sont protégés "
            "(config.PROTECTED_PROCESS_NAMES) et ne sont jamais terminés.",
            "",
            "NETTOYAGE",
            f"{len(cleaner.get_tasks())} tâches reposent sur une whitelist de caches connus.",
            "Aucun dossier privé d'un autre utilisateur n'est ciblé.",
            "Les fichiers de cache concernés sont supprimés directement : ce sont des "
            "fichiers régénérables, pas des documents personnels.",
            "La tâche optionnelle « Corbeille » (désactivée par défaut) vide la Corbeille "
            "uniquement si l'utilisateur la coche.",
            "",
            "RÉVERSIBILITÉ",
            "Démarrage : valeurs déplacées vers la clé Software\\Microsoft\\TheGoldenClean\\"
            "DisabledStartup (HKCU ou HKLM selon l'entrée) et raccourcis vers "
            "%APPDATA%\\The Golden Clean\\backups\\startup.",
            "Restauration possible à tout moment depuis l'onglet 04 DÉMARRAGE.",
            "Doublons et fichiers choisis dans l'onglet STOCKAGE : envoi à la Corbeille Windows.",
            "",
            "JOURNALISATION",
            "Chaque action est tracée dans %APPDATA%\\The Golden Clean\\the_golden_clean.log "
            "et consultable dans l'onglet 09 JOURNAL.",
        ]
    )


def _parse_log_entries(text: str) -> list[dict]:
    """Convertit le journal en {horodatage, action, detail}.

    Deux formats sont acceptés : ``horodatage|action|détail`` et le format
    historique de l'application ``[horodatage] [NIVEAU] message``.
    """
    entries: list[dict] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if "|" in line:
            parts = line.split("|", 2)
            entries.append(
                {
                    "horodatage": parts[0].strip(),
                    "action": parts[1].strip(),
                    "detail": parts[2].strip() if len(parts) > 2 else "",
                }
            )
            continue
        if line.startswith("[") and "]" in line:
            first_end = line.find("]")
            stamp = line[1:first_end].strip()
            rest = line[first_end + 1:].strip()
            action, detail = "", rest
            if rest.startswith("["):
                second_end = rest.find("]")
                if second_end != -1:
                    action = rest[1:second_end].strip()
                    detail = rest[second_end + 1:].strip()
            entries.append(
                {"horodatage": stamp, "action": action, "detail": detail}
            )
            continue
        entries.append({"horodatage": "", "action": "", "detail": line})
    return entries


def _log_line_fields(raw: str) -> dict:
    """Décompose une ligne réelle du journal sans jamais la modifier."""
    line = raw.strip()
    timestamp = action = detail = ""
    if line.startswith("[") and "]" in line:
        first_end = line.find("]")
        timestamp = line[1:first_end].strip()
        rest = line[first_end + 1:].strip()
        if rest.startswith("["):
            second_end = rest.find("]")
            if second_end != -1:
                action = rest[1:second_end].strip()
                detail = rest[second_end + 1:].strip()
            else:
                detail = rest
        else:
            detail = rest
    elif "|" in line:
        parts = line.split("|", 2)
        timestamp = parts[0].strip()
        action = parts[1].strip()
        detail = parts[2].strip() if len(parts) > 2 else ""
    else:
        detail = line
    return {
        "raw": raw,
        "timestamp": timestamp,
        "action": action,
        "detail": detail,
        "date": timestamp[:10] if len(timestamp) >= 10 and timestamp[4:5] == "-" else "",
        "haystack": line.casefold(),
    }


def _valid_log_date(value) -> str:
    """Retourne une date AAAA-MM-JJ valide, ou '' si le filtre est ignoré."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return ""
    return text


def filter_log_lines(
    text: str, query: str = "", start_date: str = "", end_date: str = "",
    category: str = "",
) -> tuple[list[str], int, list[str]]:
    """Filtre les lignes réelles du journal.

    Retourne ``(lignes correspondantes, nombre total de lignes, actions vues)``.
    Aucune ligne n'est réécrite : seul l'affichage est filtré.
    """
    fields = [_log_line_fields(line) for line in text.splitlines()]
    needle = str(query or "").strip().casefold()
    start = _valid_log_date(start_date)
    end = _valid_log_date(end_date)
    wanted = str(category or "").strip().casefold()
    if wanted in ("", "toutes", "all"):
        wanted = ""
    selected: list[str] = []
    actions: set[str] = set()
    for item in fields:
        if item["action"]:
            actions.add(item["action"])
        if needle and needle not in item["haystack"]:
            continue
        if start and (not item["date"] or item["date"] < start):
            continue
        if end and (not item["date"] or item["date"] > end):
            continue
        if wanted and item["action"].casefold() != wanted:
            continue
        selected.append(item["raw"])
    return selected, len(fields), sorted(actions)


# ---------------------------------------------------------------------------
# Console DEV — suivi des deux projets, versions, builds et publication stable.
# Aucune action n'est déclenchée automatiquement : tout passe par un clic.
# ---------------------------------------------------------------------------
DEV_PC_ROOT = Path(r"C:\Users\youssef\Documents\netoiyage pc\YoussefTuto14")
DEV_FLUTTER_ROOT = Path(r"C:\Users\youssef\Documents\netoiyage pc\YoussefTuto14Flutter")
DEV_REPOS = {
    "pc": {
        "label": "PC",
        "root": DEV_PC_ROOT,
        "repo": "yousseftuto14/the-golden-clean",
        "id": "1475274218",
        "artifact": DEV_PC_ROOT / "dist" / "Installateur The Golden Clean.exe",
    },
    "android": {
        "label": "ANDROID",
        "root": DEV_FLUTTER_ROOT,
        "repo": "yousseftuto14/the-golden-clean-android",
        "id": "1475116472",
        "artifact": DEV_FLUTTER_ROOT / "build" / "app" / "outputs" / "flutter-apk" / "app-release.apk",
    },
}
DEV_EXCLUDED_DIRS = {"build", "dist", ".git", "__pycache__", ".dart_tool", ".idea"}
DEV_EXCLUDED_SUFFIXES = (
    ".exe", ".msi", ".spec", ".pyc", ".dll", ".so", ".dmg", ".apk", ".app", ".bin",
)
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
DEV_MAX_WATCHED_FILES = 4000


def _dev_read_version(path: Path, pattern: str) -> str:
    try:
        match = re.search(pattern, path.read_text(encoding="utf-8", errors="replace"))
        return match.group(1) if match else "—"
    except Exception:
        return "—"


def _dev_semver_ok(value) -> bool:
    """Stable uniquement : aucun suffixe '-beta', '-rc', etc."""
    return bool(SEMVER_RE.fullmatch(str(value or "").strip()))


def _dev_artifact_info(path: Path) -> tuple[int, str]:
    """Taille réelle et SHA-256 d'un artefact existant."""
    if not path.is_file():
        return 0, "—"
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _dev_scan_tree(root: Path) -> dict[str, tuple[int, int]]:
    """mtime_ns + taille des sources ; dossiers d'artefacts et binaires exclus."""
    snapshot: dict[str, tuple[int, int]] = {}
    if not root.is_dir():
        return snapshot
    for directory, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in DEV_EXCLUDED_DIRS]
        for name in filenames:
            if name.lower().endswith(DEV_EXCLUDED_SUFFIXES):
                continue
            path = Path(directory) / name
            try:
                stat = path.stat()
            except OSError:
                continue
            snapshot[str(path.relative_to(root))] = (stat.st_mtime_ns, stat.st_size)
            if len(snapshot) >= DEV_MAX_WATCHED_FILES:
                return snapshot
    return snapshot


def _dev_git_output(root: Path, *args: str) -> str:
    """Commande git en lecture seule, jamais de modification du dépôt."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True, text=True, timeout=10,
        )
    except Exception as exc:
        return f"git indisponible : {type(exc).__name__}"
    if done.returncode != 0:
        return (done.stderr or "git : commande en échec").strip()[:2000]
    return (done.stdout or "(aucune différence)").strip()[:4000]


def _dev_github_token() -> str:
    """PAT via git credential fill uniquement ; jamais affiché ni journalisé."""
    result = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True, text=True, timeout=20,
    )
    if result.returncode != 0:
        raise RuntimeError("git credential fill a échoué (identifiants GitHub indisponibles).")
    token = username = ""
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            if key.strip().lower() == "password":
                token = value.strip()
            elif key.strip().lower() == "username":
                username = value.strip()
    if not token and username.startswith(("ghp_", "github_pat_", "gho_", "ghu_", "ghs_")):
        token = username  # certains helpers stockent le PAT comme identifiant
    if not token:
        raise RuntimeError("Aucun token GitHub renvoyé par git credential fill.")
    return token


def _dev_http_json(method: str, url: str, token: str, payload: dict | None = None) -> dict:
    """Appel API minimal ; le token ne sort jamais de la mémoire."""
    offline.require("Console Dev (API GitHub)")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "TheGoldenClean-DevConsole",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            raw = response.read().decode("utf-8", errors="replace")
            status = response.status
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code} sur {method} {url} : {detail}") from None
    except Exception as exc:
        raise RuntimeError(f"Appel GitHub impossible : {type(exc).__name__}") from None
    if status not in (200, 201):
        raise RuntimeError(f"Réponse GitHub inattendue : HTTP {status}.")
    return json.loads(raw) if raw else {}


def _dev_create_release(repo_id: str, repo_slug: str, token: str, payload: dict) -> dict:
    """ID de dépôt d'abord (évite le 301 non suivi des POST /repos/...)."""
    urls = (
        f"https://api.github.com/repositories/{repo_id}/releases",
        f"https://api.github.com/repos/{repo_slug}/releases",
    )
    last: Exception | None = None
    for url in urls:
        try:
            return _dev_http_json("POST", url, token, payload)
        except Exception as exc:
            last = exc
            log(f"Console dev : création release impossible via {url.split('/')[3]} ({exc}).")
    raise last if last is not None else RuntimeError("Création release impossible.")


def _dev_parse_progress(line: str, kind: str) -> int | None:
    """Extrait un pourcentage réellement présent dans la sortie du build."""
    match = re.search(r"\b(\d{1,3})\s*%", line)
    if match:
        return max(1, min(100, int(match.group(1))))
    match = re.search(r"\[(\d)/3\]", line)
    if match:
        return {1: 5, 2: 25, 3: 55}.get(int(match.group(1)), 5)
    low = line.lower()
    if "pip install" in low:
        return 10
    if "building collect" in low or "analyse" in low or "gradle" in low:
        return 70
    if "building exe" in low:
        return 85
    if "termine" in low or "built to" in low or "apk pret" in low:
        return 95
    return None


def _dev_upload_asset(url: str, token: str, asset: Path, progress) -> dict:
    """Upload binaire par blocs : pourcentage calculé sur les octets envoyés."""
    offline.require("Console Dev (upload release)")
    parts = urllib.parse.urlsplit(url)
    target = parts.path + (f"?{parts.query}" if parts.query else "")
    total = asset.stat().st_size
    connection = http.client.HTTPSConnection(parts.netloc, timeout=120)
    try:
        connection.putrequest("POST", target, skip_accept_encoding=True)
        for key, value in (
            ("Authorization", f"Bearer {token}"),
            ("Accept", "application/vnd.github+json"),
            ("X-GitHub-Api-Version", "2022-11-28"),
            ("User-Agent", "TheGoldenClean-DevConsole"),
            ("Content-Type", "application/octet-stream"),
            ("Content-Length", str(total)),
        ):
            connection.putheader(key, value)
        connection.endheaders()
        sent = 0
        with asset.open("rb") as handle:
            while True:
                chunk = handle.read(256 * 1024)
                if not chunk:
                    break
                connection.send(chunk)
                sent += len(chunk)
                progress(max(1, min(99, int(sent * 100 / max(1, total)))))
        response = connection.getresponse()
        raw = response.read().decode("utf-8", errors="replace")
        if response.status not in (200, 201):
            raise RuntimeError(f"HTTP {response.status} lors de l'upload : {raw[:300]}")
    finally:
        connection.close()
    return json.loads(raw) if raw else {}


class TheGoldenCleanApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        # 5.4.0 — la fenêtre reste invisible jusqu'à ce que TOUTE l'interface
        # et TOUS les réglages soient prêts : aucune bascule visuelle au
        # démarrage, une seule apparition (deiconify) à la fin.
        self.withdraw()
        config.ensure_app_dirs()
        log(f"Démarrage The Golden Clean v{VERSION}")
        version_history.record_current_version(VERSION)

        # Tous les réglages persistants sont lus AVANT la création des widgets.
        self.low_ink = settings.get_low_ink()
        modernui.set_low_ink(self.low_ink)
        desktop_widgets.set_low_ink(self.low_ink)
        self.high_contrast = settings.get_high_contrast()
        modernui.set_high_contrast(self.high_contrast)
        desktop_widgets.set_high_contrast(self.high_contrast)
        self.language = settings.get_language()  # français par défaut
        self.dyslexia_mode = settings.get_dyslexia_mode()
        self.sound_enabled = settings.get_sound_enabled()
        self.compact_mode = settings.get_compact_mode()
        self.offline_mode = settings.get_offline_mode()
        self.performance_mode = settings.get_performance_mode()
        modernui.set_performance_mode(self.performance_mode)
        desktop_widgets.set_performance_mode(self.performance_mode)
        self.font_scale = settings.get_font_scale()
        self.custom_colors = settings.get_custom_colors()
        self.kiosk_mode = settings.get_kiosk_mode()
        self.preferences = settings.load()
        self.dashboard_order = settings.get_dashboard_order()
        self.photo_background = settings.get_photo_background()
        self._photo_image = None
        self._photo_preview_image = None
        self.session = session_timer.SessionTimer(on_trigger=self._on_session_end)
        # Aucun listener n'est encore enregistré : ce apply_theme() initial ne
        # peut donc pas provoquer de reconstruction après l'affichage.
        theme.apply_theme()
        try:
            ctk.set_default_color_theme("gold")  # contrôles CTk génériques
        except Exception:
            ctk.set_default_color_theme(config.COLOR_THEME)  # fallback standard

        self.title(f"{config.APP_NAME}  {VERSION}")
        self.geometry("1420x900")
        self.minsize(1120, 720)
        self.resizable(True, True)  # redimensionnement normal conservé
        icon_path = _asset_path("assets/app_icon.ico")
        if icon_path.exists():
            try:
                self.iconbitmap(str(icon_path))
            except Exception:
                pass
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        # Gel des canvas/animations pendant les ~600 premières ms.
        self._startup_settling = True
        self._startup_ready = False
        modernui.PAINT_PAUSED = True

        # État
        self.views: dict[str, ctk.CTkFrame] = {}
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self.current_view = "monitoring"
        self.monitor_service = monitor.MonitorService()
        self.storage_scanner = storage.StorageScanner()
        self.usb_scanner = usb_scan.UsbScanner()
        self.usb_drives: list[dict] = []
        self.usb_whitelist = usb_scan.load_whitelist()
        self.selected_usb_file: str | None = None
        self.selected_file: str | None = None
        self.selected_folder: str | None = None
        self.cleaning_vars: dict[str, ctk.BooleanVar] = {}
        self.task_size_labels: dict[str, ctk.CTkLabel] = {}
        self.favorite_task_ids: list[str] = favorites.load(
            [task.id for task in cleaner.get_tasks()]
        )
        self.suggestion_state: dict = {}
        # 5.9.0 — carte des modules et historique des suggestions (données locales).
        self.module_map_rows: list[dict] = []
        self.module_map_query = ctk.StringVar(value="")
        self.module_map_filter = ctk.StringVar(value="Tous")
        self.repair_choice = ctk.StringVar(value="")
        self.repair_backup_choice = ctk.StringVar(value="")
        self.voice_busy = False
        self.voice_status_text = ""
        self.cleaning_running = False
        self.clean_queue: queue.Queue = queue.Queue()
        # 5.9.0 — arrêt d'urgence : registre d'arrêts, événement de nettoyage et
        # état explicite. Le bouton reste visible en permanence dans la barre latérale.
        self.emergency = emergency.EmergencyController()
        self.emergency_stop_event = threading.Event()
        self.emergency_active = False
        self.emergency_generation = 0
        self.auto_clean_timer: str | None = None
        self.update_check_timer: str | None = None
        self.selected_process = None
        self.selected_startup = None
        self.selected_disabled = None
        self.process_search = ctk.StringVar(value="")
        self.auto_refresh = ctk.BooleanVar(value=True)
        self.poll_count = 0
        self._resize_timer: str | None = None
        self.update_busy = False  # évite deux téléchargements / lancements concurrents
        self.update_check_busy = False  # évite deux vérifications GitHub concurrentes
        self.update_history_generation = 0
        self.update_history_list_visible = False
        self.selected_update_entry: dict | None = None
        self.duplicate_groups: list[dict] = []
        self.duplicate_cancel: threading.Event | None = None
        self.duplicate_scanning = False
        self.duplicate_mode = ctk.StringVar(value="hash")
        self.duplicate_threshold = ctk.StringVar(value="0.86")
        self._dup_progress_last = 0.0
        self.compare_left_var = ctk.StringVar(value="")
        self.compare_right_var = ctk.StringVar(value="")
        self.selected_duplicate: int | None = None
        self.compare_cancel: threading.Event | None = None
        self.compare_running = False
        self.compare_result: dict | None = None
        self.dashboard_cards: dict[str, ctk.CTkFrame] = {}
        self.dashboard_selected: str | None = None
        self._drag_card: str | None = None
        self._ui_ready = False  # évite une reconstruction pendant l'initialisation
        self._rebuilding = False  # garde : aucun refresh de carte pendant une destruction
        # Mode performance : rendu allégé seulement (jamais le nettoyage/monitoring).
        self.performance_var = ctk.BooleanVar(value=self.performance_mode)
        # Faible encre : simple bascule visuelle, jamais de désactivation du
        # nettoyage ni du monitoring. Variable conservée pour l'interface.
        self.low_ink_var = ctk.BooleanVar(value=self.low_ink)
        self._log_filter_timer: str | None = None
        # Console DEV : état conservé à travers les reconstructions de thème.
        self.dev_watch_state: dict[str, dict[str, tuple[int, int]]] = {}
        self.dev_changes: list[dict] = []
        self.dev_watch_timer: str | None = None
        self.dev_busy = False
        self.dev_git_generation = 0
        self.dev_git_busy = False
        self.dev_artifact_generation = 0
        self.dev_artifact_busy = False
        self.dev_release_links: dict[str, dict[str, str]] = {}
        self.release_compare_results: list[dict] = []
        self.release_compare_generation = 0
        self.release_compare_busy = False
        self.update_assistant_results: list[dict] = []
        self.update_assistant_generation = 0
        self.update_assistant_busy = False
        self.update_assistant_queue: queue.Queue = queue.Queue()
        self._pending_theme_rebuild = False
        self.assistant_window: ctk.CTkToplevel | None = None
        self.guide_waiting_result = False
        # 5.4.0 — dashboard modulable, doublons flous, comparateur, minuteur.
        # 5.3.0 — camembert, calendrier, scan USB, contraste élevé, arabe.
        # 5.2.0 — recherche globale, rapport HTML, benchmark, exports signés.
        # 5.1.0 — thème personnalisé, texte agrandi, filtres, kiosque, LAN.
        self.file_filter = file_filters.FileFilters()
        self.duplicate_filtered: list[dict] = []
        self.filter_include_var = ctk.StringVar(value="")
        self.filter_exclude_var = ctk.StringVar(value="")
        self.filter_min_var = ctk.StringVar(value="0")
        self.filter_age_var = ctk.StringVar(value="")
        self.lan_server: lan_sync.LanServer | None = None
        self.lan_host_var = ctk.StringVar(value=lan_sync.local_ip())
        self.lan_port_var = ctk.StringVar(value=str(lan_sync.DEFAULT_PORT))
        self.lan_peer_host_var = ctk.StringVar(value=lan_sync.local_ip())
        self.lan_peer_port_var = ctk.StringVar(value=str(lan_sync.DEFAULT_PORT))
        self.lan_peer_token_var = ctk.StringVar(value="")
        self.search_var = ctk.StringVar(value="")
        self.search_var.trace_add("write", self._on_search_change)
        self.search_timer: str | None = None
        self.search_generation = 0
        self.search_popup: ctk.CTkToplevel | None = None
        self.benchmark_results: list[dict] = []
        self.benchmark_runner: benchmark.BenchmarkRunner | None = None
        self.benchmark_running = False
        self.benchmark_include_var = ctk.BooleanVar(value=True)
        # 5.5.0 — corbeille, carte thermique, historique des réglages, arborescence.
        self.recycle_items: list[dict] = []
        self.recycle_busy = False
        self.selected_recycle_index: int | None = None
        self.heat_root_var = ctk.StringVar(value=str(Path.home()))
        self.heat_cancel: threading.Event | None = None
        self.heat_busy = False
        self.settings_history_filter_timer: str | None = None
        self.settings_history_key_var = ctk.StringVar(value="TOUTES")
        self.settings_history_source_var = ctk.StringVar(value="TOUTES")
        self.settings_history_search_var = ctk.StringVar(value="")
        self.settings_history_start_var = ctk.StringVar(value="")
        self.settings_history_end_var = ctk.StringVar(value="")
        self.tree_path: str | None = None
        self.tree_selected_path: str | None = None
        self.tree_cancel: threading.Event | None = None
        self.tree_busy = False
        self.tree_size_cache: dict[str, dict] = {}
        self.tree_root_var = ctk.StringVar(value="")

        _refresh_font_constants()  # applique l'échelle avant la création des polices
        # Fond photo : Canvas créé PREMIER, donc toujours derrière la barre
        # latérale et le contenu. Aucune géométrie n'est modifiée ensuite.
        self.photo_canvas = tk.Canvas(
            self, highlightthickness=0, bd=0, takefocus=False,
            bg=COLORS["bg"],
        )
        self.photo_canvas.place(x=0, y=0, relwidth=1, relheight=1)
        # Construction complète hors écran, puis une seule apparition.
        self._build_sidebar()
        self._build_content()
        self._register_emergency_stops()
        if self.dyslexia_mode:
            dyslexia.apply_to(self, force=True)  # avant la première apparition
        if self.compact_mode:
            compact.apply_to(self, force=True)  # en place, avant la première apparition
        self._apply_kiosk_state()
        self._apply_photo_background()
        self.show_view("monitoring")
        self.widget_manager = desktop_widgets.WidgetManager(self, self.monitor_service)
        self.bind("<Configure>", self._on_root_configure)
        self.bind("<Escape>", self._on_escape)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.update_idletasks()  # géométrie figée avant l'apparition
        theme.register_listener(self._on_theme_changed)
        i18n.register_listener(self._on_language_changed)
        self._ui_ready = True
        self.deiconify()  # UNE SEULE fois, après la construction complète
        self.after(620, self._finish_startup)

    def _finish_startup(self) -> None:
        """Libère canvas/animations/monitoring après la phase de stabilisation."""
        if not self.winfo_exists():
            return
        self._startup_settling = False
        self._startup_ready = True
        modernui.PAINT_PAUSED = False
        self._repaint_all(self)
        if self.photo_background:
            self._apply_photo_background()  # taille réelle connue après affichage
        self.monitor_service.start()
        self._record_permission(
            permission_log.EVENT_SERVICE,
            "Service de monitoring activé",
            "Collecte locale CPU / RAM / GPU / réseau",
        )
        self.widget_manager.restore_all()
        self.after(80, self._poll)
        self.after(80, self._animate)
        # 5.9.0 — contrôle en lecture seule au démarrage : une corruption est
        # journalisée et proposée dans Outils, jamais restaurée automatiquement.
        self.repair_issues = settings_repair.startup_check()
        if settings.should_auto_clean():
            self.auto_clean_timer = self.after(4800, self._auto_clean_startup)
        # Mise à jour automatique (HTTPS + taille + SHA-256, UAC seulement).
        # Le mode hors ligne bloque ce timer AVANT tout appel réseau.
        self.update_check_timer = self.after(2200, lambda: self._check_updates(explicit=False))
        log("Interface stabilisée avant affichage (aucune reconstruction de thème).")

    def _auto_clean_startup(self) -> None:
        self.auto_clean_timer = None
        if self.emergency_active or self.emergency_stop_event.is_set():
            log("Auto-nettoyage au démarrage annulé par l'arrêt d'urgence.")
            return
        tasks = [task for task in cleaner.get_tasks() if not task.caution]
        results = cleaner.clean_tasks(tasks, stop_event=self.emergency_stop_event)
        freed = sum(item.freed_bytes for item in results)
        settings.mark_auto_clean_done()
        log(f"Auto-nettoyage au démarrage : {utils.format_size(freed)} libérés")
        if self._alive(getattr(self, "freed_chart", None)):
            self.freed_chart.refresh()

    def _record_permission(
        self,
        kind: str,
        action: str,
        detail: str = "",
        status: str = permission_log.STATUS_DONE,
    ) -> None:
        """Trace un événement réel dans le journal local des permissions."""
        permission_log.record(kind, action, detail, status)
        if self.current_view == "tools":
            self._refresh_permission_ui()

    def _request_admin(self) -> None:
        """Élévation UAC explicite : journalisée avant l'appel système."""
        self._record_permission(
            permission_log.EVENT_UAC,
            "Élévation UAC demandée",
            "Bouton ÉLÉVATION ADMIN",
            permission_log.STATUS_REQUEST,
        )
        utils.request_admin()

    def _sound(self, kind: str) -> None:
        """Son court de fin d'opération, silencieux en mode performance."""
        sound.play(kind, performance_mode=self.performance_mode)

    # ==================================================================
    # 5.9.0 — arrêt d'urgence (bouton permanent de la barre latérale)
    # ==================================================================
    TIMER_ATTRIBUTES = (
        "auto_clean_timer", "update_check_timer", "search_timer",
        "dev_watch_timer", "_resize_timer", "_log_filter_timer",
        "settings_history_filter_timer",
    )

    def _cancel_scheduled_timers(self) -> None:
        """Annule les tâches planifiées internes non critiques (after())."""
        for attribute in self.TIMER_ATTRIBUTES:
            timer = getattr(self, attribute, None)
            if not timer:
                continue
            try:
                self.after_cancel(timer)
            except Exception:
                pass
            setattr(self, attribute, None)

    def _register_emergency_stops(self) -> None:
        """Enregistre TOUS les arrêts déjà existants, sans en créer de nouveaux."""
        for name, callback in (
            ("doublons", self._cancel_duplicate_scan),
            ("comparateur", self._cancel_compare),
            ("benchmark", self._cancel_benchmark),
            ("usb", self._cancel_usb_scan),
            ("carte thermique", self._heat_cancel),
            ("arborescence", self._tree_cancel),
            ("recherche", self._close_search_popup),
            ("lan", self._lan_stop),
        ):
            self.emergency.register(name, callback)

    def _trigger_emergency(self) -> None:
        """Arrêt immédiat et cohérent : scans, timers, nettoyage, retour accueil."""
        if self.emergency_active:
            messagebox.showinfo(
                "Arrêt d'urgence", "Arrêt déjà demandé. Réactive les actions pour repartir.",
                parent=self,
            )
            return
        self.emergency_active = True
        self.emergency_generation += 1
        self.emergency_stop_event.set()
        self._cancel_scheduled_timers()
        self.session.armed = False  # minuteur : tâche planifiée non critique
        results = self.emergency.stop_all()
        self._set_cleaning_enabled(False)
        self.show_view("monitoring")
        stopped = sum(1 for ok in results.values() if ok)
        label = getattr(self, "emergency_status_label", None)
        if self._alive(label):
            label.configure(
                text=(
                    f"ARRÊT D'URGENCE — {stopped}/{len(results)} opérations arrêtées. "
                    "Suppressions déjà appliquées : voir NETTOYAGE."
                )
            )
        log(
            f"Arrêt d'urgence : {stopped}/{len(results)} arrêts, timers annulés, "
            "retour à l'accueil. Nettoyage interrompu proprement entre deux éléments ; "
            "toute suppression déjà appliquée reste irréversible et est signalée dans "
            "le journal et l'interface NETTOYAGE."
        )

    def _reactivate_after_emergency(self) -> None:
        """Réactivation explicite : aucun redémarrage automatique d'opération."""
        if self.cleaning_running:
            messagebox.showinfo(
                "Arrêt d'urgence", "Le nettoyage en cours termine : réactive ensuite.",
                parent=self,
            )
            return
        self.emergency_active = False
        self.emergency_stop_event.clear()
        self.emergency.last_results = {}
        self._set_cleaning_enabled(True)
        self._refresh_voice_ui()
        self._refresh_suggestions()
        label = getattr(self, "emergency_status_label", None)
        if self._alive(label):
            label.configure(text="Actions réactivées après arrêt d'urgence.")
        log("Arrêt d'urgence : actions réactivées explicitement par l'utilisateur.")

    def _set_cleaning_enabled(self, enabled: bool) -> None:
        """Désactive les actions de nettoyage en attente sans casser les widgets."""
        for attribute in (
            "clean_button", "estimate_button", "quick_clean_button",
            "suggestion_select_button", "suggestion_ignore_button", "voice_button",
        ):
            button = getattr(self, attribute, None)
            if not self._alive(button):
                continue
            wanted = "normal" if enabled and not self.cleaning_running else "disabled"
            button.configure(state=wanted)
        checkbox = getattr(self, "auto_clean_check", None)
        if self._alive(checkbox):
            checkbox.configure(state="normal" if enabled else "disabled")
        button = getattr(self, "reactivate_button", None)
        if self._alive(button):
            button.configure(state="disabled" if enabled else "normal")

    def _network_allowed(self, label: str) -> bool:
        """Bloque une action réseau locale si le mode hors ligne est actif."""
        if not offline.guard(label):
            messagebox.showinfo(
                "Mode hors ligne",
                "Mode hors ligne actif : aucune connexion réseau n'a été effectuée.",
                parent=self,
            )
            return False
        return True

    def _on_root_configure(self, event=None) -> None:
        """Suspend les canvas pendant le resize : aucun saccadé visible.

        Pendant les ~600 premières ms, la géométrie est figée : aucun
        décalage de widgets n'est traité ni repeint avant l'apparition.
        """
        if getattr(self, "_startup_settling", False):
            return
        if event is not None and event.widget is not self:
            return
        modernui.PAINT_PAUSED = True
        if self._resize_timer:
            try:
                self.after_cancel(self._resize_timer)
            except Exception:
                pass
        self._resize_timer = self.after(240, self._end_resize)

    def _end_resize(self) -> None:
        self._resize_timer = None
        modernui.PAINT_PAUSED = False
        self._repaint_all(self)
        if self.photo_background:
            # Simple redimensionnement de l'image : aucune reconstruction de
            # l'interface, aucune modification de géométrie des vues.
            self._apply_photo_background()

    def _repaint_all(self, widget) -> None:
        painter = getattr(widget, "_paint", None)
        if callable(painter):
            schedule_paint(widget, painter, 20)
        try:
            for child in widget.winfo_children():
                self._repaint_all(child)
        except Exception:
            pass

    def _on_close(self) -> None:
        self._cancel_scheduled_timers()
        if self.emergency_stop_event is not None:
            self.emergency_stop_event.set()
        self.emergency.stop_all()
        if self.dev_watch_timer:
            try:
                self.after_cancel(self.dev_watch_timer)
            except Exception:
                pass
            self.dev_watch_timer = None
        if self.assistant_window is not None:
            try:
                self.assistant_window.destroy()
            except Exception:
                pass
            self.assistant_window = None
        self.monitor_service.stop()
        self.storage_scanner.cancel()
        self.usb_scanner.cancel()
        if self.duplicate_cancel is not None:
            self.duplicate_cancel.set()
        if self.compare_cancel is not None:
            self.compare_cancel.set()
        if self.lan_server is not None:
            self.lan_server.stop()
            self.lan_server = None
        if self.benchmark_runner is not None:
            self.benchmark_runner.cancel()
        if self.heat_cancel is not None:
            self.heat_cancel.set()
        if self.tree_cancel is not None:
            self.tree_cancel.set()
        self._close_search_popup()
        self.widget_manager.save()
        self.destroy()

    # ==================================================================
    # Apparence : theme.apply_theme() est la fonction centralisée.
    # ==================================================================
    def _set_appearance(self, choice: str) -> None:
        """Or / Clair, Or / Sombre, Bleu Nuit ou Custom (jamais pendant une opération)."""
        mode = settings.normalize_appearance(choice)
        if mode == theme.current_mode() and config.APPEARANCE == mode:
            return
        if mode == "Custom":
            # Le bouton Custom applique aussi les couleurs choisies dans À propos.
            self.custom_colors = settings.set_custom_colors(
                self.custom_colors.get("custom_accent", settings.DEFAULTS["custom_accent"]),
                self.custom_colors.get("custom_bg", settings.DEFAULTS["custom_bg"]),
                self.custom_colors.get("custom_text", settings.DEFAULTS["custom_text"]),
            )
            self._refresh_custom_swatches()
        if (
            self.cleaning_running or self.duplicate_scanning
            or self.benchmark_running or self.usb_scanner.busy()
        ):
            messagebox.showinfo(
                tr("Affichage"),
                tr("Nettoyage ou analyse en cours : attends la fin de l'opération."),
                parent=self,
            )
            self._refresh_appearance_buttons()
            return
        theme.apply_theme(mode, persist=True)

    def _refresh_appearance_buttons(self) -> None:
        """Met en évidence le mode courant dans l'onglet À propos."""
        buttons = getattr(self, "appearance_buttons", {})
        active = theme.current_mode()
        for mode, button in buttons.items():
            selected = mode == active
            button.configure(
                fg_color=COLORS["accent"] if selected else COLORS["panel_light"],
                hover_color=tint(COLORS["accent"], 0.7) if selected else COLORS["border"],
                text_color=COLORS["bg"] if selected else COLORS["text"],
                border_width=1,
                border_color=tint(COLORS["accent"], 0.5),
            )

    def _on_theme_changed(self, _mode: str) -> None:
        """Bascula l'interface hors du callback du bouton (widget détruit ensuite)."""
        if not self._ui_ready:
            return
        self.after(0, self._rebuild_ui)

    def _on_language_changed(self, _lang: str) -> None:
        """Change de langue hors du callback : même reconstruction différée."""
        if not self._ui_ready:
            return
        self.language = i18n.current_language()
        self.after(0, self._rebuild_ui)

    def _flush_pending_rebuild(self) -> None:
        """Applique un changement visuel différé à la fin d'une opération."""
        if (
            self._pending_theme_rebuild
            and not self.cleaning_running
            and not self.duplicate_scanning
            and not self.benchmark_running
            and not self.usb_scanner.busy()
            and not self.heat_busy
            and not self.tree_busy
        ):
            self._pending_theme_rebuild = False
            self._rebuild_ui()

    def _rebuild_ui(self) -> None:
        """Reconstruit les vues avec la palette active, sans toucher aux canvas en cours."""
        if not self.winfo_exists():
            return
        self._rebuilding = True
        if (
            self.cleaning_running or self.duplicate_scanning
            or self.benchmark_running or self.usb_scanner.busy()
            or self.heat_busy or self.tree_busy
        ):
            # Garde identique à celle du sélecteur : jamais pendant une opération.
            self._pending_theme_rebuild = True
            self._rebuilding = False
            return
        self._close_search_popup()
        if self._log_filter_timer:
            try:
                self.after_cancel(self._log_filter_timer)
            except Exception:
                pass
            self._log_filter_timer = None
        if self.settings_history_filter_timer:
            try:
                self.after_cancel(self.settings_history_filter_timer)
            except Exception:
                pass
            self.settings_history_filter_timer = None
        if self.heat_cancel is not None:
            self.heat_cancel.set()
        if self.tree_cancel is not None:
            self.tree_cancel.set()
        _refresh_font_constants()  # mêmes gardes, polices recalculées avant reconstruction
        dyslexia.clear()  #anciennes références de widgets : styles d'origine oubliés
        compact.clear()  # 5.8.0 — idem pour la densité compacte
        # Ne détruire que la coquille : les Toplevel (widgets bureau) sont aussi
        # des enfants de la racine Tk et doivent être restaurés séparément.
        for name in ("sidebar", "content_root"):
            shell = getattr(self, name, None)
            if shell is not None:
                try:
                    shell.destroy()
                except Exception:
                    pass
        self.views.clear()
        self.nav_buttons.clear()
        self.cleaning_vars.clear()
        self.task_size_labels.clear()
        self.selected_process = None
        self.selected_startup = None
        self.selected_disabled = None
        self.selected_file = None
        self.selected_folder = None
        self.selected_duplicate = None
        self.selected_usb_file = None
        self._build_sidebar()
        self._build_content()
        if self.dyslexia_mode:
            dyslexia.apply_to(self, force=True)
        if self.compact_mode:
            compact.apply_to(self, force=True)
        self._apply_kiosk_state()
        self._apply_photo_background()
        self._rebuilding = False
        self.show_view(self.current_view)
        self.widget_manager.retheme_all()
        if self.assistant_window is not None:
            try:
                self._guide_render()  # palette également rafraîchie dans l'assistant
            except Exception:
                pass
        log(
            f"Interface reconstruite — apparence {theme.current_mode()}, "
            f"faible encre {'activée' if self.low_ink else 'désactivée'}, "
            f"contraste {'activé' if self.high_contrast else 'désactivé'}, "
            f"compact {'activé' if self.compact_mode else 'désactivé'}, "
            f"langue {self.language}."
        )

    # ==================================================================
    # Coquille
    # ==================================================================
    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, width=228, corner_radius=0, fg_color=COLORS["bg"])
        self.sidebar = sidebar
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_rowconfigure(99, weight=1)

        mark = ctk.CTkFrame(
            sidebar, width=58, height=58, corner_radius=16,
            fg_color=tint(COLORS["accent"], 0.12),
            border_width=1, border_color=tint(COLORS["accent"], 0.55),
        )
        mark.pack(pady=(26, 12))
        ctk.CTkLabel(
            mark, text="TGC", font=FONT_LOGO,
            text_color=COLORS["accent"],
        ).place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(
            sidebar, text="The Golden Clean", font=FONT_BRAND,
            text_color=COLORS["text"],
        ).pack()
        ctk.CTkLabel(
            sidebar, text=APP_TAGLINE, font=FONT_CAPS,
            text_color=tint(COLORS["accent"], 0.8),
        ).pack(pady=(2, 2))
        ctk.CTkLabel(
            sidebar, text=f"BUILD {VERSION} / GEEK EDITION", font=FONT_TINY_MONO,
            text_color=COLORS["text_muted"],
        ).pack(pady=(0, 20))

        ctk.CTkFrame(sidebar, height=1, fg_color=COLORS["border"]).pack(
            fill="x", padx=18, pady=(0, 12)
        )

        for key, number, label in NAV:
            button = ctk.CTkButton(
                sidebar,
                text=f"  {number}   {tr(label)}",
                anchor=rtl_anchor(), height=40, font=FONT_BODY,
                fg_color="transparent", text_color=COLORS["text_muted"],
                hover_color=COLORS["panel_light"], corner_radius=9,
                command=lambda item=key: self.show_view(item),
            )
            button.pack(fill="x", padx=12, pady=2)
            self.nav_buttons[key] = button

        # 5.9.0 — bouton d'urgence TOUJOURS visible, au-dessus de la barre inférieure.
        self.emergency_button = ctk.CTkButton(
            sidebar, text=tr("ARRÊT D'URGENCE"), height=44, font=FONT_BUTTON,
            anchor=rtl_anchor(), fg_color=COLORS["danger"],
            hover_color=COLORS["danger_hover"], text_color=COLORS["bg"],
            corner_radius=10, command=self._trigger_emergency,
        )
        self.emergency_button.pack(fill="x", padx=12, pady=(14, 2))
        attach_tooltip(
            self.emergency_button,
            "Arrête les scans et le nettoyage en cours, annule les tâches "
            "planifiées non critiques et revient à l'accueil.",
        )
        self.emergency_status_label = ctk.CTkLabel(
            sidebar, text="Aucun arrêt d'urgence.", font=FONT_TINY_MONO,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(), justify=rtl_justify(),
            wraplength=200,
        )
        self.emergency_status_label.pack(fill="x", padx=12, pady=(0, 4))
        self.reactivate_button = ctk.CTkButton(
            sidebar, text=tr("RÉACTIVER LES ACTIONS"), height=34, font=FONT_SMALL,
            anchor=rtl_anchor(), fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            state="disabled", command=self._reactivate_after_emergency,
        )
        self.reactivate_button.pack(fill="x", padx=12, pady=(0, 4))

        bottom = ctk.CTkFrame(sidebar, fg_color=COLORS["panel"], corner_radius=14)
        bottom.pack(fill="x", padx=12, pady=(0, 16), side="bottom")
        self.clock = ctk.CTkLabel(
            bottom, text="--:--:--", font=FONT_LOGO, width=110,
            text_color=COLORS["accent"], anchor=rtl_anchor(),
        )
        self.clock.pack(anchor=rtl_anchor(), padx=14, pady=(12, 0))
        self.session_timer_label = ctk.CTkLabel(
            bottom, text="SESSION —", font=FONT_SMALL, width=150,
            text_color=COLORS["info"], anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.session_timer_label.pack(fill="x", anchor=rtl_anchor(), padx=14, pady=(2, 0))
        self._refresh_session_timer_ui()
        self.admin_status = ctk.CTkLabel(
            bottom, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.admin_status.pack(fill="x", padx=14, pady=(2, 6))
        if not utils.is_admin():
            ctk.CTkButton(
                bottom, text="ÉLÉVATION ADMIN", font=FONT_SMALL, height=28,
                anchor=rtl_anchor(),
                fg_color=COLORS["orange"], hover_color=tint(COLORS["orange"], 0.8),
                text_color=COLORS["bg"], command=self._request_admin,
            ).pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkCheckBox(
            bottom, text=tr("MODE PERFORMANCE"), variable=self.performance_var,
            font=FONT_SMALL, checkbox_width=14, checkbox_height=14,
            fg_color=COLORS["accent"], hover_color=tint(COLORS["accent"], 0.7),
            command=self._toggle_performance_mode,
        ).pack(fill="x", padx=12, pady=(2, 0))
        self.perf_status_label = ctk.CTkLabel(
            bottom, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.perf_status_label.pack(fill="x", padx=14, pady=(0, 10))
        self._refresh_performance_ui()

    def _build_content(self) -> None:
        root = ctk.CTkFrame(self, fg_color=COLORS["bg"], corner_radius=0)
        self.content_root = root
        root.grid(row=0, column=1, sticky="nsew")
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(root, height=74, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(18, 2))
        self.header_title = ctk.CTkLabel(
            header, text="", font=FONT_TITLE, text_color=COLORS["text"],
            anchor=rtl_anchor()
        )
        self.header_title.pack(side="left")

        # Recherche globale : lecture seule, résultats cliquables (debounce 200 ms).
        search_box = ctk.CTkFrame(
            header, corner_radius=12, fg_color=COLORS["panel"],
            border_width=1, border_color=COLORS["border"],
        )
        search_box.pack(side="right", padx=(0, 12))
        self.search_entry = ctk.CTkEntry(
            search_box, width=270, height=32, textvariable=self.search_var,
            placeholder_text=tr("RECHERCHE GLOBALE"), font=FONT_SMALL,
            fg_color=COLORS["bg"], border_color=COLORS["border"],
            text_color=COLORS["text"], corner_radius=10,
        )
        self.search_entry.pack(side="left", padx=(10, 4), pady=6)
        self.search_entry.bind("<Return>", lambda _event: self._open_search_results())
        ctk.CTkButton(
            search_box, text="↗", width=34, height=30, font=FONT_SMALL,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], corner_radius=9,
            command=self._open_search_results,
        ).pack(side="right", padx=(0, 6), pady=6)

        status = ctk.CTkFrame(
            header, corner_radius=14, fg_color=COLORS["panel"],
            border_width=1, border_color=COLORS["border"],
        )
        status.pack(side="right")
        self.live = ctk.CTkLabel(
            status, text=tr("● LIVE"), font=FONT_SMALL, text_color=COLORS["green"]
        )
        self.live.pack(side="left", padx=12, pady=6)
        self.header_stats = ctk.CTkLabel(
            status, text="CPU —   RAM —", font=FONT_MONO,
            text_color=COLORS["text_muted"],
        )
        self.header_stats.pack(side="left", padx=(0, 12))
        # Bouton de sortie du mode kiosque : créé une fois par reconstruction,
        # masqué tant que le mode kiosque est inactif (voir _apply_kiosk_state).
        self.kiosk_exit_button = ctk.CTkButton(
            status, text=tr("QUITTER LE MODE KIOSQUE"), font=FONT_SMALL, height=30,
            fg_color=COLORS["danger"], hover_color=COLORS["danger_hover"],
            text_color=COLORS["bg"], corner_radius=10,
            command=self._exit_kiosk,
        )

        ctk.CTkLabel(
            root,
            text=tr("SYSTÈME PROTÉGÉ  ·  aucun fichier Windows, antivirus ou pare-feu modifié"),
            font=FONT_SMALL, text_color=tint(COLORS["green"], 0.85), anchor=rtl_anchor(),
            justify=rtl_justify(),
        ).grid(row=1, column=0, sticky="ew", padx=28, pady=(0, 8))

        holder = ctk.CTkFrame(root, fg_color="transparent")
        holder.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 18))
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)

        for key, builder in (
            ("monitoring", self._build_monitoring),
            ("processes", self._build_processes),
            ("cleaning", self._build_cleaning),
            ("startup", self._build_startup),
            ("storage", self._build_storage),
            ("widgets", self._build_widgets),
            ("tools", self._build_tools),
            ("statistics", self._build_statistics),
            ("log", self._build_log),
            ("about", self._build_about),
            ("dev", self._build_dev),
            ("tree", self._build_tree),
        ):
            view = ctk.CTkFrame(holder, fg_color="transparent")
            view.grid(row=0, column=0, sticky="nsew")
            builder(view)
            self.views[key] = view

    def show_view(self, key: str) -> None:
        self.current_view = key
        if key != "dev" and getattr(self, "dev_watch_timer", None):
            # Le surveillance 2 s s'arrête hors de l'onglet : aucun thread ou
            # timer fantôme ne continue à scanner les projets en arrière-plan.
            try:
                self.after_cancel(self.dev_watch_timer)
            except Exception:
                pass
            self.dev_watch_timer = None
        for name, view in self.views.items():
            view.tkraise() if name == key else view.lower()
        titles = {
            "monitoring": "Centre de contrôle",
            "processes": "Processus & mémoire",
            "cleaning": "Nettoyage intégral",
            "startup": "Démarrage système",
            "storage": "Analyse du stockage",
            "widgets": "Widgets du bureau",
            "tools": "Outils avancés",
            "statistics": "Statistiques · 30 jours",
            "log": "Journal des opérations",
            "about": "Signature",
            "dev": "Console dev · suivi & publication",
            "tree": "Arborescence · navigation sûre",
        }
        self.header_title.configure(text=tr(titles.get(key, key)))
        for name, button in self.nav_buttons.items():
            button.configure(
                fg_color=tint(COLORS["accent"], 0.13) if name == key else "transparent",
                text_color=COLORS["accent"] if name == key else COLORS["text_muted"],
            )
        if key == "processes":
            self._refresh_processes()
        elif key == "cleaning":
            self._populate_tasks()
            self._refresh_profiles()
            if self._alive(getattr(self, "freed_chart", None)):
                self.freed_chart.refresh()
        elif key == "startup":
            self._refresh_startup()
        elif key == "storage":
            self._refresh_storage_ui()
            self._refresh_usb_ui()
        elif key == "widgets":
            self._refresh_widgets_ui()
        elif key == "log":
            self._refresh_log()
            self._refresh_calendar()
        elif key == "tools":
            self._refresh_history()
            self._refresh_filtered_files()
            self._refresh_settings_history_ui()
            self._refresh_module_map()
            self._refresh_suggestion_history_ui()
            self._refresh_repair_ui()
        elif key == "statistics":
            self._refresh_statistics()
        elif key == "about":
            self._refresh_update_history()
        elif key == "dev":
            self._dev_on_show()
        elif key == "tree":
            self._tree_refresh_view()

    # ==================================================================
    # Recherche globale (lecture seule, navigation via show_view)
    # ==================================================================
    def _on_search_change(self, *_args) -> None:
        """Debounce 200 ms : la recherche n'est lancée qu'après une pause."""
        if self.search_timer:
            try:
                self.after_cancel(self.search_timer)
            except Exception:
                pass
        self.search_timer = self.after(self._search_debounce_ms(), self._run_global_search)

    def _run_global_search(self) -> None:
        self.search_timer = None
        query = self.search_var.get().strip()
        self.search_generation += 1
        generation = self.search_generation
        if not query:
            self._close_search_popup()
            return

        def worker() -> None:
            try:
                results = global_search.search(query)
            except Exception as exc:
                log(f"Recherche globale impossible : {exc}", "WARNING")
                results = []
            self.after(
                0,
                lambda: self._show_search_results(results, generation, query),
            )

        threading.Thread(target=worker, daemon=True, name="TGC-Search").start()

    def _open_search_results(self) -> None:
        """Ouvre (ou rafraîchit) la liste des résultats sans modification des sources."""
        query = self.search_var.get().strip()
        if not query:
            messagebox.showinfo(
                "Recherche globale",
                "Saisis un terme pour chercher dans le journal, l'historique, "
                "les profils, les tâches, les applications protégées et les réglages.",
                parent=self,
            )
            return
        if self._alive(self.search_popup):
            self.search_popup.lift()
            return
        self._run_global_search()

    def _show_search_results(self, results: list[dict], generation: int, query: str) -> None:
        if generation != self.search_generation or not self.winfo_exists():
            return
        popup = self.search_popup
        if not self._alive(popup):
            popup = ctk.CTkToplevel(self)
            popup.title("Recherche globale — résultats")
            popup.transient(self)
            popup.geometry("820x400")
            popup.protocol("WM_DELETE_WINDOW", self._close_search_popup)
            self.search_popup = popup
            popup.grid_columnconfigure(0, weight=1)
            popup.grid_rowconfigure(2, weight=1)
            self.search_status_label = ctk.CTkLabel(
                popup, text="", font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="w",
            )
            self.search_status_label.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 4))
            self.search_result_list = ModernList(
                popup,
                columns=[
                    {"key": "source", "label": "SOURCE", "width": 150, "font": FONT_SMALL},
                    {"key": "title", "label": "ÉLÉMENT", "width": 190, "font": FONT_SMALL},
                    {"key": "snippet", "label": "EXTRAIT (DONNÉES RÉELLES)", "font": FONT_SMALL},
                ],
                row_height=30, height=280,
                on_select=self._on_search_select,
                on_double=self._on_search_select,
            )
            self.search_result_list.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 10))
            try:
                popup.geometry(
                    f"820x400+{max(0, self.winfo_rootx() + 260)}+"
                    f"{max(0, self.winfo_rooty() + 110)}"
                )
            except Exception:
                pass
        rows = [
            {
                "source": item.get("source", ""),
                "title": item.get("title", ""),
                "snippet": item.get("snippet", ""),
                "target_view": item.get("target_view", ""),
            }
            for item in results
        ]
        self.search_result_list.set_rows(rows)
        self.search_status_label.configure(
            text=(
                f"{len(rows)} résultat(s) pour « {query[:60]} » — "
                "clique sur une ligne pour ouvrir l'onglet correspondant "
                "(200 résultats maximum)."
            )
        )
        self.search_popup.deiconify()
        self.search_popup.lift()

    def _on_search_select(self, row: dict) -> None:
        target = str(row.get("target_view", ""))
        self._close_search_popup()
        if target in self.views:
            self.show_view(target)
        else:
            log(f"Recherche globale : vue cible inconnue ({target!r}).", "WARNING")

    def _close_search_popup(self) -> None:
        if self.search_timer:
            try:
                self.after_cancel(self.search_timer)
            except Exception:
                pass
            self.search_timer = None
        popup = getattr(self, "search_popup", None)
        if self._alive(popup):
            try:
                popup.destroy()
            except Exception:
                pass
        self.search_popup = None

    # ==================================================================
    # Monitoring
    # ==================================================================
    def _build_monitoring(self, parent: ctk.CTkFrame) -> None:
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure((0, 1, 2, 3), weight=1)

        ctk.CTkLabel(
            scroll, text=tr("TÉLÉMÉTRIE SYSTÈME  /  FLUX CONTINU"),
            font=FONT_SMALL, text_color=COLORS["text_muted"], anchor=rtl_anchor(),
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        # 5.4.0 — ordre des cartes modulable : glisser-déposer, flèches du
        # clavier et boutons Monter/Descendre. Aucune carte n'est supprimée.
        toolbar = ctk.CTkFrame(scroll, fg_color="transparent")
        toolbar.grid(row=0, column=2, columnspan=2, sticky="e", pady=(0, 12))
        self.dashboard_selection_label = ctk.CTkLabel(
            toolbar, text="", font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(), width=150,
        )
        self.dashboard_selection_label.pack(side="left", padx=(0, 8))
        for text, command in (
            (tr("▲ MONTER"), lambda: self._move_dashboard_card(self.dashboard_selected, -1)),
            (tr("▼ DESCENDRE"), lambda: self._move_dashboard_card(self.dashboard_selected, 1)),
            (tr("RÉINITIALISER L'ORDRE"), self._reset_dashboard_order),
        ):
            ctk.CTkButton(
                toolbar, text=text, height=28, font=FONT_SMALL,
                anchor=rtl_anchor(), fg_color=COLORS["panel_light"],
                hover_color=COLORS["border"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["text"],
                command=command,
            ).pack(side="left", padx=(0, 6))

        self.dashboard_container = ctk.CTkFrame(scroll, fg_color="transparent")
        self.dashboard_container.grid(row=1, column=0, columnspan=4, sticky="nsew")
        for column in range(4):
            self.dashboard_container.grid_columnconfigure(column, weight=1)

        self.cpu_card = StatCard(self.dashboard_container, tr("PROCESSEUR"), COLORS["accent"])
        self.ram_card = StatCard(self.dashboard_container, tr("MÉMOIRE VIVE"), COLORS["green"])
        self.gpu_card = StatCard(self.dashboard_container, tr("GRAPHIQUES"), COLORS["purple"])
        self.net_card = NetworkCard(self.dashboard_container)
        self.dashboard_cards = {
            "cpu": self.cpu_card, "ram": self.ram_card,
            "gpu": self.gpu_card, "net": self.net_card,
        }
        attach_tooltip(
            self.cpu_card,
            tr("ORDRE DES CARTES — GLISSER-DÉPOSER OU FLÈCHES"),
        )
        self._render_dashboard_order()

        top_frame = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        top_frame.grid(row=2, column=0, columnspan=3, sticky="nsew", pady=(14, 0))
        top_frame.grid_columnconfigure(0, weight=1)
        top_frame.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(top_frame, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 4))
        ctk.CTkLabel(
            head, text="CONSOMMATEURS EN DIRECT", font=FONT_H3,
            text_color=COLORS["text"],
        ).pack(side="left")
        ctk.CTkLabel(
            head, text="CALCUL EN ARRIÈRE-PLAN", font=FONT_SMALL,
            text_color=COLORS["text_muted"],
        ).pack(side="right")
        self.top_list = ModernList(
            top_frame,
            columns=[
                {"key": "name", "label": "PROCESSUS"},
                {"key": "cpu", "label": "CPU", "kind": "bar",
                 "width": 110, "max": 100, "color": COLORS["accent"], "suffix": "%"},
                {"key": "memory", "label": "RAM", "kind": "bar",
                 "width": 130, "max": 1024, "color": COLORS["green"], "suffix": "Mo"},
                {"key": "pid", "label": "PID", "width": 70},
            ],
            row_height=36, height=260,
        )
        self.top_list.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 8))

        actions = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        actions.grid(row=2, column=3, sticky="nsew", padx=(10, 0), pady=(14, 0))
        ctk.CTkLabel(
            actions, text="ACTIONS RAPIDES", font=FONT_H3, text_color=COLORS["text"]
        ).pack(anchor="w", padx=16, pady=(14, 10))

        for text, color, command in (
            ("LIBÉRER LA RAM", COLORS["green"], self._free_ram),
            ("FERMER APPS SÛRES", COLORS["orange"], self._close_all_safe),
            ("APPLIS PROTÉGÉES", COLORS["purple"], self._open_whitelist),
            ("NETTOYAGE RAPIDE", COLORS["orange"], self._performance_mode),
            ("RAPPORT SYSTÈME", COLORS["info"], self._export_report),
            ("GESTION DÉMARRAGE", COLORS["pink"], lambda: self.show_view("startup")),
            ("NETTOYAGE COMPLET", COLORS["accent"], self._quick_full_clean),
        ):
            ctk.CTkButton(
                actions, text=text, height=38, font=FONT_BODY, anchor="w",
                fg_color=tint(color, 0.16), hover_color=tint(color, 0.32),
                text_color=color, border_width=1,
                border_color=tint(color, 0.4), command=command,
            ).pack(fill="x", padx=14, pady=4)

        self.perf_action_button = ctk.CTkButton(
            actions, text="", height=38, font=FONT_BODY, anchor="w",
            fg_color=tint(COLORS["info"], 0.16), hover_color=tint(COLORS["info"], 0.32),
            text_color=COLORS["info"], border_width=1,
            border_color=tint(COLORS["info"], 0.4),
            command=self._toggle_performance_mode,
        )
        self.perf_action_button.pack(fill="x", padx=14, pady=4)
        self._refresh_performance_ui()

        ctk.CTkLabel(
            actions,
            text="Chaque action exclut le système, la sécurité\n"
                 "et tes applications protégées.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify="left", anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 16))

    # ------------------------------------------------------------------
    # 5.4.0 — tableau de bord modulable (drag & drop + clavier)
    # ------------------------------------------------------------------
    def _render_dashboard_order(self) -> None:
        """Replace les quatre cartes dans l'ordre persistant, sans en perdre."""
        container = getattr(self, "dashboard_container", None)
        if not self._alive(container):
            return
        self.dashboard_order = settings.get_dashboard_order()
        for index, card_id in enumerate(self.dashboard_order):
            card = self.dashboard_cards.get(card_id)
            if card is None or not self._alive(card):
                continue
            card.grid(
                row=0, column=index, sticky="nsew",
                padx=(0 if index == 0 else 10, 0),
            )
            self._dashboard_bind_tree(card, card_id)
        if self.dashboard_selected not in self.dashboard_order:
            self.dashboard_selected = self.dashboard_order[0] if self.dashboard_order else None
        self._refresh_dashboard_selection_ui()

    def _dashboard_bind_tree(self, widget, card_id: str) -> None:
        """Attache glisser-déposer et flèches à la carte et à ses enfants."""
        if getattr(widget, "_tgc_dash_bound", False):
            return
        widget._tgc_dash_bound = True
        widget.bind(
            "<ButtonPress-1>",
            lambda event=None, key=card_id: self._dashboard_press(key, event), add="+",
        )
        widget.bind(
            "<B1-Motion>", lambda event=None: self._dashboard_motion(event), add="+",
        )
        widget.bind(
            "<ButtonRelease-1>", lambda _event=None: self._dashboard_release(), add="+",
        )
        widget.bind(
            "<Up>", lambda _event=None, key=card_id: self._move_dashboard_card(key, -1), add="+",
        )
        widget.bind(
            "<Left>", lambda _event=None, key=card_id: self._move_dashboard_card(key, -1), add="+",
        )
        widget.bind(
            "<Down>", lambda _event=None, key=card_id: self._move_dashboard_card(key, 1), add="+",
        )
        widget.bind(
            "<Right>", lambda _event=None, key=card_id: self._move_dashboard_card(key, 1), add="+",
        )
        try:
            for child in widget.winfo_children():
                self._dashboard_bind_tree(child, card_id)
        except Exception:
            pass

    def _dashboard_press(self, card_id: str, _event=None) -> None:
        self.dashboard_selected = card_id
        self._drag_card = card_id
        self._refresh_dashboard_selection_ui()

    def _dashboard_motion(self, event=None) -> None:
        card_id = getattr(self, "_drag_card", None)
        container = getattr(self, "dashboard_container", None)
        if not card_id or not self._alive(container):
            return
        try:
            width = max(1, container.winfo_width())
            offset = int(event.x_root - container.winfo_rootx())
            column = max(0, min(3, offset * 4 // width))
        except Exception:
            return
        order = list(self.dashboard_order)
        try:
            current = order.index(card_id)
        except ValueError:
            return
        if column == current:
            return
        order.pop(current)
        order.insert(column, card_id)
        self.dashboard_order = settings.set_dashboard_order(order)
        self._render_dashboard_order()
        log(f"Tableau de bord : « {card_id} » déplacé en position {column + 1}.")

    def _dashboard_release(self) -> None:
        self._drag_card = None

    def _move_dashboard_card(self, card_id: str | None, delta: int) -> None:
        if not card_id:
            messagebox.showinfo(
                tr("Affichage"), tr("Sélectionne une carte dans le tableau de bord."),
                parent=self,
            )
            return
        before = list(self.dashboard_order)
        self.dashboard_order = settings.move_dashboard_card(card_id, delta)
        self.dashboard_selected = card_id
        self._render_dashboard_order()
        if before != self.dashboard_order:
            log(f"Tableau de bord : « {card_id} » déplacé au clavier ({delta:+d}).")

    def _reset_dashboard_order(self) -> None:
        self.dashboard_order = settings.reset_dashboard_order()
        self.dashboard_selected = self.dashboard_order[0] if self.dashboard_order else None
        self._render_dashboard_order()
        log("Tableau de bord : ordre d'origine restauré.")

    def _refresh_dashboard_selection_ui(self) -> None:
        label = getattr(self, "dashboard_selection_label", None)
        if not self._alive(label):
            return
        names = {"cpu": "PROCESSEUR", "ram": "MÉMOIRE", "gpu": "GPU", "net": "RÉSEAU"}
        selected = names.get(self.dashboard_selected, "—")
        label.configure(text=f"{tr(selected)}  ·  {tr('ORDRE DES CARTES — GLISSER-DÉPOSER OU FLÈCHES')}")

    @staticmethod
    def _alive(widget) -> bool:
        """Un widget peut être détruit par une reconstruction de thème."""
        try:
            return widget is not None and bool(widget.winfo_exists())
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Mode performance : seulement le rendu, jamais la surveillance.
    # ------------------------------------------------------------------
    def _ui_poll_ms(self) -> int:
        return config.PERF_POLL_MS if self.performance_mode else config.POLL_MS

    def _ui_tick_ms(self) -> int:
        return config.PERF_UI_TICK_MS if self.performance_mode else config.UI_TICK_MS

    def _search_debounce_ms(self) -> int:
        return config.PERF_SEARCH_DEBOUNCE_MS if self.performance_mode else 180

    def _toggle_performance_mode(self) -> None:
        """Retour instantané : un clic rétablit le rendu normal."""
        enabled = bool(self.performance_var.get())
        self.performance_mode = settings.set_performance_mode(enabled)
        modernui.set_performance_mode(self.performance_mode)
        desktop_widgets.set_performance_mode(self.performance_mode)
        if self._alive(getattr(self, "freed_chart", None)):
            self.freed_chart.max_points = (
                config.PERF_CHART_POINTS if self.performance_mode else 60
            )
            self.freed_chart.refresh()
        self._refresh_statistics()
        self._refresh_performance_ui()
        log(f"Mode performance (rendu) : {'activé' if enabled else 'désactivé'}")

    def _refresh_performance_ui(self) -> None:
        label = getattr(self, "perf_status_label", None)
        if self._alive(label):
            label.configure(
                text=("RENDU ALLÉGÉ · monitoring actif"
                      if self.performance_mode else "RENDU NORMAL · monitoring actif"),
                text_color=COLORS["info"] if self.performance_mode else COLORS["text_muted"],
            )
        button = getattr(self, "perf_action_button", None)
        if self._alive(button):
            button.configure(
                text=("RENDU PERFORMANCE : ON  (clic = OFF)"
                      if self.performance_mode else "RENDU PERFORMANCE : OFF  (clic = ON)")
            )

    def _toggle_low_ink(self) -> None:
        """Rendu plat : réversible, compatible avec les 3 thèmes et performance.

        Refusé pendant un nettoyage/une analyse, exactement comme un changement
        de thème. Le nettoyage et le monitoring restent toujours actifs.
        """
        enabled = not self.low_ink
        if not self._guard_visual_change():
            self.low_ink_var.set(self.low_ink)
            self._refresh_low_ink_ui()
            return
        self.low_ink = settings.set_low_ink(enabled)
        self.low_ink_var.set(self.low_ink)
        modernui.set_low_ink(self.low_ink)
        desktop_widgets.set_low_ink(self.low_ink)
        theme.apply_theme()  # notifie les listeners -> reconstruction différée
        self._refresh_low_ink_ui()
        log(f"Mode faible encre : {'activé' if self.low_ink else 'désactivé'}")

    def _refresh_low_ink_ui(self) -> None:
        button = getattr(self, "low_ink_button", None)
        if self._alive(button):
            button.configure(
                text=tr("FAIBLE ENCRE : ON  (clic = OFF)")
                if self.low_ink else tr("FAIBLE ENCRE : OFF  (clic = ON)"),
                fg_color=COLORS["accent"] if self.low_ink else COLORS["panel_light"],
                text_color=COLORS["bg"] if self.low_ink else COLORS["text"],
            )

    def _toggle_high_contrast(self) -> None:
        """Contraste renforcé persistant, refusé pendant nettoyage ou scan."""
        if not self._guard_visual_change():
            return
        enabled = not self.high_contrast
        self.high_contrast = theme.apply_high_contrast(enabled, persist=True)
        modernui.set_high_contrast(self.high_contrast)
        desktop_widgets.set_high_contrast(self.high_contrast)
        self._refresh_high_contrast_ui()

    def _refresh_high_contrast_ui(self) -> None:
        button = getattr(self, "high_contrast_button", None)
        if self._alive(button):
            button.configure(
                text=tr("CONTRASTE ÉLEVÉ : ON  (clic = OFF)")
                if self.high_contrast else tr("CONTRASTE ÉLEVÉ : OFF  (clic = ON)"),
                fg_color=COLORS["accent"] if self.high_contrast else COLORS["panel_light"],
                text_color=COLORS["bg"] if self.high_contrast else COLORS["text"],
            )

    def _refresh_dyslexia_ui(self) -> None:
        button = getattr(self, "dyslexia_button", None)
        if self._alive(button):
            button.configure(
                text=(
                    tr("MODE DYSLEXIE : ON  (clic = OFF)")
                    if self.dyslexia_mode else tr("MODE DYSLEXIE : OFF  (clic = ON)")
                ),
                fg_color=COLORS["accent"] if self.dyslexia_mode else COLORS["panel_light"],
                text_color=COLORS["bg"] if self.dyslexia_mode else COLORS["text"],
            )

    def _toggle_dyslexia(self) -> None:
        """Bascule persistance + application en place (jamais de rebuild)."""
        self.dyslexia_mode = settings.set_dyslexia_mode(not self.dyslexia_mode)
        dyslexia.apply_to(self, force=self.dyslexia_mode)
        self._refresh_dyslexia_ui()
        self._refresh_appearance_buttons()
        log(
            f"Mode dyslexie : {'activé' if self.dyslexia_mode else 'désactivé'} "
            "(sans reconstruction de l'interface)."
        )

    def _refresh_sound_ui(self) -> None:
        button = getattr(self, "sound_button", None)
        if self._alive(button):
            button.configure(
                text=(
                    tr("SONS DISCRETS : ON  (clic = OFF)")
                    if self.sound_enabled else tr("SONS DISCRETS : OFF  (clic = ON)")
                ),
                fg_color=COLORS["accent"] if self.sound_enabled else COLORS["panel_light"],
                text_color=COLORS["bg"] if self.sound_enabled else COLORS["text"],
            )

    def _toggle_sound(self) -> None:
        """Active ou coupe les sons discrets, immédiatement et sans rebuild."""
        self.sound_enabled = settings.set_sound_enabled(not self.sound_enabled)
        self._refresh_sound_ui()
        log(f"Sons discrets : {'activés' if self.sound_enabled else 'désactivés'}.")

    def _refresh_offline_ui(self) -> None:
        """État du mode hors ligne visible en permanence dans À propos."""
        button = getattr(self, "offline_button", None)
        if self._alive(button):
            button.configure(
                text=(
                    tr("MODE HORS LIGNE : ON  (clic = OFF)")
                    if self.offline_mode else tr("MODE HORS LIGNE : OFF  (clic = ON)")
                ),
                fg_color=COLORS["accent"] if self.offline_mode else COLORS["panel_light"],
                text_color=COLORS["bg"] if self.offline_mode else COLORS["text"],
            )
        label = getattr(self, "offline_status_label", None)
        if self._alive(label):
            label.configure(
                text=(
                    "Aucun appel réseau automatique (updater, comparateur, assistant, "
                    "Console Dev, LAN). Une vérification explicitement demandée "
                    "affiche un avertissement avant la connexion."
                    if self.offline_mode else
                    "Appels réseau automatiques autorisés (updater HTTPS stable, "
                    "comparateur et assistant). Zéro télémétrie dans tous les cas."
                )
            )

    def _toggle_offline_mode(self) -> None:
        """Bascule persistance du mode hors ligne, sans reconstruction."""
        self.offline_mode = settings.set_offline_mode(not self.offline_mode)
        self._refresh_offline_ui()
        if self.offline_mode:
            self._cancel_scheduled_timers()
        log(f"Mode hors ligne : {'activé' if self.offline_mode else 'désactivé'}.")

    def _refresh_compact_ui(self) -> None:
        button = getattr(self, "compact_button", None)
        if self._alive(button):
            button.configure(
                text=(
                    tr("MODE COMPACT : ON  (clic = OFF)")
                    if self.compact_mode else tr("MODE COMPACT : OFF  (clic = ON)")
                ),
                fg_color=COLORS["accent"] if self.compact_mode else COLORS["panel_light"],
                text_color=COLORS["bg"] if self.compact_mode else COLORS["text"],
            )

    def _toggle_compact(self) -> None:
        """Densité compacte : styles appliqués en place, sans rebuild ni déplacement."""
        self.compact_mode = settings.set_compact_mode(not self.compact_mode)
        compact.apply_to(self, force=self.compact_mode)
        self._refresh_compact_ui()
        log(
            f"Mode compact : {'activé' if self.compact_mode else 'désactivé'} "
            "(sans reconstruction de l'interface)."
        )

    def _toggle_language(self, lang: str) -> None:
        """Bascule FR/AR avec la même garde que les changements visuels."""
        if not self._guard_visual_change():
            return
        if i18n.current_language() == settings.normalize_language(lang):
            return
        self.language = i18n.set_language(lang)  # notifie -> reconstruction différée
        self._refresh_language_ui()

    def _refresh_language_ui(self) -> None:
        buttons = getattr(self, "language_buttons", {})
        for code, button in buttons.items():
            selected = code == i18n.current_language()
            button.configure(
                fg_color=COLORS["accent"] if selected else COLORS["panel_light"],
                text_color=COLORS["bg"] if selected else COLORS["text"],
                border_width=1, border_color=COLORS["accent"],
            )

    def _guard_visual_change(self) -> bool:
        """Refuse toute reconstruction pendant un nettoyage ou un scan."""
        if (
            self.cleaning_running or self.duplicate_scanning
            or self.benchmark_running or self.usb_scanner.busy()
        ):
            messagebox.showinfo(
                tr("Affichage"),
                tr("Nettoyage ou analyse en cours : attends la fin de l'opération."),
                parent=self,
            )
            return False
        return True

    # ------------------------------------------------------------------
    # 5.6.0 — fond photo local : aucun rebuild, contraste selon luminance.
    # ------------------------------------------------------------------
    def _photo_image_for(self, path: str, max_width: int, max_height: int):
        """PhotoImage redimensionné ; Pillow reste optionnel."""
        try:
            from PIL import ImageTk  # type: ignore[import-not-found]

            if theme.Image is not None:
                with theme.Image.open(path) as source:
                    source = source.convert("RGB")
                    source.thumbnail((max(1, max_width), max(1, max_height)))
                    return ImageTk.PhotoImage(source)
        except Exception as exc:
            log(f"Aperçu Pillow indisponible : {exc}", "DEBUG")
        try:
            picture = tk.PhotoImage(file=path, master=self)
            factor = max(
                1,
                picture.width() // max(1, max_width),
                picture.height() // max(1, max_height),
            )
            return picture.subsample(factor) if factor > 1 else picture
        except Exception as exc:
            log(f"Fond photo illisible : {exc}", "WARNING")
            return None

    def _preview_image_for(self, path: str, width: int, height: int):
        """Aperçu CTkImage (HiDPI) quand Pillow est présent, sinon PhotoImage."""
        try:
            if theme.Image is not None:
                return ctk.CTkImage(
                    light_image=theme.Image.open(path), size=(width, height)
                )
        except Exception as exc:
            log(f"Aperçu CTkImage indisponible : {exc}", "DEBUG")
        return self._photo_image_for(path, width, height)

    def _restore_photo_containers(self) -> None:
        for name in ("sidebar", "content_root"):
            widget = getattr(self, name, None)
            if self._alive(widget):
                widget.configure(fg_color=COLORS["bg"])
        for name in ("header_title", "session_timer_label"):
            widget = getattr(self, name, None)
            if self._alive(widget):
                widget.configure(text_color=COLORS["text"])
        for name in ("admin_status", "perf_status_label"):
            widget = getattr(self, name, None)
            if self._alive(widget):
                widget.configure(text_color=COLORS["text_muted"])

    def _apply_photo_background(self, notify: bool = False) -> bool:
        """Applique ou retire le fond photo sans reconstruire l'interface."""
        canvas = getattr(self, "photo_canvas", None)
        if not self._alive(canvas):
            return False
        canvas.delete("all")
        self._photo_image = None
        canvas.configure(bg=COLORS["bg"])
        path = settings.get_photo_background()
        self.photo_background = path
        if not path:
            self._restore_photo_containers()
            self._refresh_photo_ui()
            return True
        image = self._photo_image_for(
            path, max(1, self.winfo_width()), max(1, self.winfo_height())
        )
        if image is None:
            settings.set_photo_background("")  # ne jamais afficher un réglage menteur
            self.photo_background = ""
            if notify:
                messagebox.showwarning(
                    "Fond photo",
                    "Cette image ne peut pas être affichée. Le fond photo a été retiré.",
                    parent=self,
                )
            self._refresh_photo_ui()
            return False
        self._photo_image = image
        canvas.create_image(
            max(1, self.winfo_width()) // 2, max(1, self.winfo_height()) // 2,
            image=image, anchor="center",
        )
        color = theme.photo_text_color(path, master=self) or COLORS["text"]
        for name in ("sidebar", "content_root"):
            widget = getattr(self, name, None)
            if self._alive(widget):
                widget.configure(fg_color="transparent")
        for name in ("header_title", "session_timer_label"):
            widget = getattr(self, name, None)
            if self._alive(widget):
                widget.configure(text_color=color)
        for name in ("admin_status", "perf_status_label"):
            widget = getattr(self, name, None)
            if self._alive(widget):
                widget.configure(text_color=color)
        self._refresh_photo_ui()
        return True

    def _refresh_photo_ui(self) -> None:
        self._photo_preview_image = None
        label = getattr(self, "photo_preview_label", None)
        if self._alive(label):
            path = settings.get_photo_background()
            if path:
                preview = self._preview_image_for(path, 300, 120)
                if preview is not None:
                    self._photo_preview_image = preview
                    label.configure(image=preview, text="")
                else:
                    label.configure(image=None, text="Aperçu indisponible.")
            else:
                label.configure(image=None, text="Aucune image de fond.")
        button = getattr(self, "photo_remove_button", None)
        if self._alive(button):
            button.configure(state="normal" if self.photo_background else "disabled")

    def _choose_photo_background(self) -> None:
        if not self._guard_visual_change():
            return
        patterns = " ".join("*" + suffix for suffix in config.PHOTO_SUFFIXES)
        path = filedialog.askopenfilename(
            title="Choisir une image de fond locale",
            filetypes=[("Images", patterns), ("Tous les fichiers", "*.*")],
            parent=self,
        )
        if not path:
            return
        normalized = settings.set_photo_background(path)
        if not normalized:
            messagebox.showerror(
                "Fond photo",
                "Image invalide : fichier local, format image et taille ≤ 12 Mo requis.",
                parent=self,
            )
            return
        self._apply_photo_background(notify=True)
        log(f"Fond photo enregistré : {normalized}")

    def _remove_photo_background(self) -> None:
        if not self._guard_visual_change():
            return
        settings.set_photo_background("")
        self._apply_photo_background()
        log("Fond photo retiré.")

    # ------------------------------------------------------------------
    # Thème personnalisé (4e mode) et taille du texte
    # ------------------------------------------------------------------
    def _set_font_scale(self, scale) -> None:
        """Persiste 1.0 / 1.15 / 1.30 puis reconstruit sous les gardes habituelles."""
        if not self._guard_visual_change():
            self._refresh_font_scale_buttons()
            return
        self.font_scale = settings.set_font_scale(scale)
        _refresh_font_constants()
        theme.apply_theme()  # notifie les listeners -> reconstruction différée
        self._refresh_font_scale_buttons()
        log(f"Échelle du texte : {self.font_scale:g} enregistrée.")

    def _refresh_font_scale_buttons(self) -> None:
        buttons = getattr(self, "font_scale_buttons", {})
        for value, button in buttons.items():
            selected = abs(float(value) - settings.get_font_scale()) < 0.001
            button.configure(
                fg_color=COLORS["accent"] if selected else COLORS["panel_light"],
                text_color=COLORS["bg"] if selected else COLORS["text"],
                border_width=1,
                border_color=tint(COLORS["accent"], 0.5),
            )

    def _choose_custom_color(self, key: str) -> None:
        """Sélecteur tkinter.colorchooser ; rien n'est appliqué avant APPLIQUER."""
        titles = {
            "custom_accent": "Accent personnalisé",
            "custom_bg": "Fond personnalisé",
            "custom_text": "Texte personnalisé",
        }
        chosen = colorchooser.askcolor(
            color=self.custom_colors.get(key, settings.DEFAULTS[key]),
            title=titles.get(key, "Couleur personnalisée"),
            parent=self,
        )
        if not chosen or not chosen[1]:
            return
        color = settings.normalize_hex_color(chosen[1])
        if not color:
            messagebox.showerror("Couleur", "Format attendu : #RRGGBB.", parent=self)
            return
        self.custom_colors[key] = color
        self._refresh_custom_swatches()

    def _refresh_custom_swatches(self) -> None:
        swatches = getattr(self, "custom_swatches", {})
        for key, button in swatches.items():
            color = self.custom_colors.get(key, settings.DEFAULTS[key])
            button.configure(fg_color=color, hover_color=color)

    def _apply_custom_theme(self) -> None:
        """Valide les 3 couleurs #RRGGBB puis bascule en mode Custom."""
        if not self._guard_visual_change():
            return
        self.custom_colors = settings.set_custom_colors(
            self.custom_colors.get("custom_accent", settings.DEFAULTS["custom_accent"]),
            self.custom_colors.get("custom_bg", settings.DEFAULTS["custom_bg"]),
            self.custom_colors.get("custom_text", settings.DEFAULTS["custom_text"]),
        )
        self._refresh_custom_swatches()
        theme.apply_theme("Custom", persist=True)
        self._refresh_appearance_buttons()
        log("Thème personnalisé appliqué (couleurs #RRGGBB validées).")

    # ------------------------------------------------------------------
    # Mode kiosque : plein écran réversible, jamais un verrouillage.
    # ------------------------------------------------------------------
    def _apply_kiosk_state(self) -> None:
        """Cache la navigation et montre le bouton de sortie si kiosque actif."""
        try:
            if bool(self.attributes("-fullscreen")) != bool(self.kiosk_mode):
                self.attributes("-fullscreen", bool(self.kiosk_mode))
        except Exception:
            pass
        sidebar = getattr(self, "sidebar", None)
        if sidebar is not None and self._alive(sidebar):
            try:
                sidebar.grid_remove() if self.kiosk_mode else sidebar.grid()
            except Exception:
                pass
        button = getattr(self, "kiosk_exit_button", None)
        if self._alive(button):
            try:
                if self.kiosk_mode:
                    button.pack(side="right", padx=(8, 0))
                else:
                    button.pack_forget()
            except Exception:
                pass

    def _refresh_kiosk_ui(self) -> None:
        button = getattr(self, "kiosk_toggle_button", None)
        if self._alive(button):
            button.configure(
                text=("MODE KIOSQUE : ON  (clic = OFF)"
                      if self.kiosk_mode else "MODE KIOSQUE : OFF  (clic = ON)"),
                fg_color=COLORS["danger"] if self.kiosk_mode else COLORS["panel_light"],
                text_color=COLORS["bg"] if self.kiosk_mode else COLORS["text"],
            )

    def _toggle_kiosk(self) -> None:
        """Bascule réversible. Aucun service Windows n'est modifié."""
        enabled = not self.kiosk_mode
        if enabled and not self._guard_visual_change():
            return
        self.kiosk_mode = settings.set_kiosk_mode(enabled)
        self._apply_kiosk_state()
        self._refresh_kiosk_ui()
        log(
            f"Mode kiosque : {'activé' if enabled else 'désactivé'} "
            "(affichage seulement — pas un verrouillage de sécurité)."
        )
        if enabled:
            messagebox.showinfo(
                "Mode kiosque",
                "Plein écran activé : Échap ou le bouton « QUITTER LE MODE KIOSQUE » "
                "permettent de revenir en arrière.\n\n"
                "Ce n'est PAS un verrouillage de sécurité : Windows reste accessible "
                "(Alt+Tab). Defender, antivirus, pare-feu, nettoyage et monitoring "
                "restent inchangés.",
                parent=self,
            )

    def _exit_kiosk(self) -> None:
        if not self.kiosk_mode:
            return
        if not messagebox.askyesno(
            "Quitter le mode kiosque",
            "Le mode kiosque est un simple plein écran, PAS un verrouillage : "
            "Windows reste accessible (Alt+Tab).\n\nQuitter le mode kiosque ?",
            parent=self,
        ):
            return
        self.kiosk_mode = settings.set_kiosk_mode(False)
        self._apply_kiosk_state()
        self._refresh_kiosk_ui()
        log("Mode kiosque quitté (confirmation utilisateur).")

    def _on_escape(self, _event=None) -> None:
        if self.kiosk_mode:
            self._exit_kiosk()

    # ------------------------------------------------------------------
    # 5.4.0 — minuteur de session (notification locale, zéro action auto)
    # ------------------------------------------------------------------
    def _refresh_session_timer_ui(self) -> None:
        label = getattr(self, "session_timer_label", None)
        if not self._alive(label):
            return
        label.configure(text=self.session.label(), anchor=rtl_anchor())

    def _on_session_end(self, config: dict) -> None:
        """Appelé une fois à la fin : notification déjà envoyée, aucun auto."""
        self._refresh_session_timer_ui()
        if not config.get("reminder"):
            return
        minutes = config["effective_minutes"]
        if messagebox.askyesno(
            tr("Minuteur de session terminé."),
            tr("Aucune action automatique — que veux-tu faire ?") +
            f"\n\n{minutes} min se sont écoulées.\n\n" +
            tr("NETTOYER MAINTENANT") + " / " + tr("PLUS TARD"),
            parent=self,
        ):
            log("Minuteur de session : l'utilisateur choisit « nettoyer maintenant ».")
            self.show_view("cleaning")
        else:
            log("Minuteur de session : rappel reporté par l'utilisateur.")

    def _toggle_session_timer(self) -> None:
        enabled = bool(getattr(self, "session_enabled_var", ctk.BooleanVar(value=False)).get())
        self.session.config = settings.set_session_timer(enabled=enabled)
        self.session.reload()
        self._refresh_session_timer_ui()
        self._refresh_session_ui()
        log(f"Minuteur de session : {'activé' if enabled else 'désactivé'} (aucune action auto).")
        self._record_permission(
            permission_log.EVENT_SERVICE,
            f"Minuteur de session {'activé' if enabled else 'désactivé'}",
            "Service interne local, aucune action automatique",
        )

    def _set_session_minutes(self, choice) -> None:
        raw = str(choice or "").strip()
        if raw == tr("PERSONNALISÉ"):
            minutes = 0
        else:
            try:
                minutes = int(raw)
            except ValueError:
                minutes = 60
        self.session.config = settings.set_session_timer(minutes=minutes)
        self.session.reload()
        self._refresh_session_timer_ui()
        self._refresh_session_ui()

    def _set_session_custom(self) -> None:
        try:
            custom = int(float(str(self.session_custom_var.get()).strip()))
        except ValueError:
            custom = 45
        self.session.config = settings.set_session_timer(minutes=0, custom=custom)
        self.session.reload()
        self._refresh_session_timer_ui()
        self._refresh_session_ui()

    def _toggle_session_reminder(self) -> None:
        reminder = bool(self.session_reminder_var.get())
        self.session.config = settings.set_session_timer(reminder=reminder)
        self.session.reload()
        self._refresh_session_ui()

    def _rearm_session(self) -> None:
        self.session.reload()
        self._refresh_session_timer_ui()
        log("Minuteur de session : réarmé manuellement.")

    def _refresh_session_ui(self) -> None:
        config = self.session.config
        variable = getattr(self, "session_enabled_var", None)
        if variable is not None:
            variable.set(bool(config["enabled"]))
        reminder = getattr(self, "session_reminder_var", None)
        if reminder is not None:
            reminder.set(bool(config["reminder"]))
        combo = getattr(self, "session_minutes_combo", None)
        if self._alive(combo):
            value = tr("PERSONNALISÉ") if config["minutes"] == 0 else str(config["minutes"])
            combo.set(value)
        entry = getattr(self, "session_custom_entry", None)
        if self._alive(entry):
            entry.delete(0, "end")
            entry.insert(0, str(config["custom"]))
        self._refresh_session_timer_ui()

    # ------------------------------------------------------------------
    # Filtres de fichiers (appliqués aux résultats réels des scans)
    # ------------------------------------------------------------------
    def _apply_file_filters(self) -> None:
        try:
            filters = file_filters.parse_filters(
                self.filter_include_var.get(),
                self.filter_exclude_var.get(),
                self.filter_min_var.get(),
                self.filter_age_var.get(),
            )
        except ValueError as exc:
            messagebox.showerror("Filtres", str(exc), parent=self)
            return
        self.file_filter = filters
        self._render_duplicate_rows()
        self._refresh_filtered_files()
        log(f"Filtres de fichiers appliqués : {filters.describe()}.")

    def _reset_file_filters(self) -> None:
        self.filter_include_var.set("")
        self.filter_exclude_var.set("")
        self.filter_min_var.set("0")
        self.filter_age_var.set("")
        self.file_filter = file_filters.FileFilters()
        self._render_duplicate_rows()
        self._refresh_filtered_files()
        log("Filtres de fichiers réinitialisés (tous les résultats affichés).")

    def _refresh_filtered_files(self) -> None:
        if not hasattr(self, "filtered_files_list"):
            return
        snapshot = self.storage_scanner.snapshot()
        items = list(snapshot.large_files)
        kept = file_filters.filter_files(items, self.file_filter)
        large = sorted(kept, key=lambda item: item.get("size", 0), reverse=True)[:60]
        old = sorted(kept, key=lambda item: str(item.get("modified", "")))[:60]

        def row(item: dict) -> dict:
            return {
                "name": str(item.get("name", "")),
                "size": utils.format_size(item.get("size", 0)),
                "modified": str(item.get("modified", "")),
                "_path": str(item.get("path", "")),
            }

        self.filtered_files_list.set_rows([row(item) for item in large])
        self.old_files_list.set_rows([row(item) for item in old])
        empty = (
            "Aucun résultat du scan ne correspond aux filtres. "
            "Le scan doit avoir été lancé depuis l'onglet STOCKAGE."
            if not kept else ""
        )
        for label in (getattr(self, "filtered_empty_label", None),
                      getattr(self, "old_empty_label", None)):
            if self._alive(label):
                label.configure(text=empty)
        status = getattr(self, "filter_status", None)
        if self._alive(status):
            status.configure(
                text=(
                    f"Fichiers affichés : {len(kept)} / {len(items)} du scan  ·  "
                    f"doublons affichés : {len(self.duplicate_filtered)} / "
                    f"{len(self.duplicate_groups)} groupes  ·  {self.file_filter.describe()}"
                    + ("" if kept else "  ·  état vide : aucun fichier correspondant.")
                )
            )

    # ------------------------------------------------------------------
    # Synchronisation locale LAN (boutons explicites uniquement)
    # ------------------------------------------------------------------
    def _refresh_lan_ui(self) -> None:
        label = getattr(self, "lan_status_label", None)
        if self._alive(label):
            running = self.lan_server is not None and self.lan_server.running
            if running and self.lan_server is not None:
                text = (
                    f"SERVEUR ACTIF — http://{self.lan_server.host}:{self.lan_server.port}  ·  "
                    "jeton affiché une seule fois au démarrage (non sauvegardé)."
                )
            else:
                text = "SERVEUR ARRÊTÉ — aucun port ouvert, aucun envoi automatique."
            label.configure(text=text)
        start = getattr(self, "lan_start_button", None)
        if self._alive(start):
            start.configure(
                text=("ARRÊTER LE SERVEUR" if self.lan_server and self.lan_server.running
                      else "DÉMARRER LE SERVEUR")
            )

    def _lan_start(self) -> None:
        if not self._network_allowed("serveur LAN local"):
            return
        if self.lan_server is not None and self.lan_server.running:
            messagebox.showinfo("LAN", "Le serveur local est déjà actif.", parent=self)
            return
        try:
            host = lan_sync.validate_host(self.lan_host_var.get())
            port = lan_sync.validate_port(self.lan_port_var.get())
            server = lan_sync.LanServer(host, port)
            server.start()
        except (ValueError, OSError) as exc:
            log(f"LAN : démarrage impossible ({exc})", "WARNING")
            self._record_permission(
                permission_log.EVENT_LAN, "Serveur LAN local demandé",
                str(exc)[:200], permission_log.STATUS_UNAVAILABLE,
            )
            messagebox.showerror("LAN", f"Démarrage impossible :\n{exc}", parent=self)
            return
        self.lan_server = server
        self._record_permission(
            permission_log.EVENT_LAN, "Serveur LAN local activé",
            f"{server.host}:{server.port} (jeton non journalisé)",
        )
        self._refresh_lan_ui()
        messagebox.showinfo(
            "Serveur LAN local",
            f"Serveur actif sur http://{server.host}:{server.port}\n\n"
            f"JETON (affiché une seule fois, jamais sauvegardé) :\n{server.token}\n\n"
            "Les pairs doivent envoyer l'en-tête X-TGC-Token. "
            "Aucun journal, secret ou fichier système n'est partagé.\n"
            "Notez-le maintenant : il ne sera plus réaffiché.",
            parent=self,
        )
        log(f"LAN : serveur local démarré sur {server.host}:{server.port} (jeton non journalisé).")

    def _lan_stop(self) -> None:
        if self.lan_server is not None:
            self.lan_server.stop()
            self.lan_server = None
            log("LAN : serveur local arrêté.")
        self._refresh_lan_ui()

    def _lan_peer(self) -> tuple[str, int, str] | None:
        try:
            host = lan_sync.validate_host(self.lan_peer_host_var.get())
            port = lan_sync.validate_port(self.lan_peer_port_var.get())
            token = str(self.lan_peer_token_var.get() or "").strip()
            if len(token) < 16:
                raise ValueError("Jeton du pair trop court (16 caractères minimum).")
            return host, port, token
        except ValueError as exc:
            messagebox.showerror("LAN", str(exc), parent=self)
            return None

    def _lan_after_apply(self) -> None:
        """Resynchronise l'état mémoire après une écriture distante validée."""
        self.preferences = settings.load()
        self.font_scale = settings.get_font_scale()
        self.custom_colors = settings.get_custom_colors()
        self.kiosk_mode = settings.get_kiosk_mode()
        self.low_ink = settings.get_low_ink()
        self.performance_mode = settings.get_performance_mode()
        self.high_contrast = settings.get_high_contrast()
        self.dyslexia_mode = settings.get_dyslexia_mode()
        self.sound_enabled = settings.get_sound_enabled()
        self.language = settings.get_language()
        self.low_ink_var.set(self.low_ink)
        self.performance_var.set(self.performance_mode)
        modernui.set_low_ink(self.low_ink)
        modernui.set_performance_mode(self.performance_mode)
        modernui.set_high_contrast(self.high_contrast)
        desktop_widgets.set_low_ink(self.low_ink)
        desktop_widgets.set_performance_mode(self.performance_mode)
        desktop_widgets.set_high_contrast(self.high_contrast)
        _refresh_font_constants()
        theme.apply_theme()  # reconstruction différée avec les mêmes gardes
        i18n.set_language(self.language)  # évite un libellé figé après un pull LAN
        self._refresh_kiosk_ui()

    def _lan_pull(self) -> None:
        if not self._network_allowed("LAN pull"):
            return
        peer = self._lan_peer()
        if peer is None:
            return
        host, port, token = peer
        self._record_permission(
            permission_log.EVENT_LAN, "Demande d'accès LAN (pull)",
            f"{host}:{port}", permission_log.STATUS_REQUEST,
        )
        try:
            data = lan_sync.pull(host, port, token)
        except Exception as exc:
            log(f"LAN : pull impossible ({exc})", "WARNING")
            messagebox.showerror("LAN — PULL", f"Récupération impossible :\n{exc}", parent=self)
            return
        counts = (
            f"{len(data['settings'])} réglage(s), {len(data['profiles'])} profil(s), "
            f"{len(data['history'])} entrée(s) d'historique."
        )
        if not messagebox.askyesno(
            "LAN — PULL (écrasement)",
            f"Pair : {host}:{port}\n\nDonnées reçues et validées : {counts}\n\n"
            "Les réglages, profils et l'historique LOCAUX seront remplacés. "
            "Une sauvegarde préalable sera créée via preferences_io dans "
            "%APPDATA%\\The Golden Clean\\backups\\lan_sync.\n\n"
            "Aucun journal, secret ou fichier système n'est transféré.\nConfirmer ?",
            parent=self,
        ):
            log("LAN : pull annulé par l'utilisateur.")
            return
        try:
            result = lan_sync.apply_payload(data)
        except Exception as exc:
            log(f"LAN : application du pull impossible ({exc})", "WARNING")
            messagebox.showerror("LAN — PULL", f"Écriture impossible :\n{exc}", parent=self)
            return
        self._lan_after_apply()
        messagebox.showinfo(
            "LAN — PULL",
            f"Import LAN terminé : {counts}\nSauvegarde : {result['backup_dir']}",
            parent=self,
        )
        log(f"LAN : pull appliqué depuis {host}:{port} (sauvegarde préalable).")

    def _lan_push(self) -> None:
        if not self._network_allowed("LAN push"):
            return
        peer = self._lan_peer()
        if peer is None:
            return
        host, port, token = peer
        try:
            payload = lan_sync.local_payload()
            lan_sync.validate_payload(payload)
        except ValueError as exc:
            log(f"LAN : push local invalide ({exc})", "WARNING")
            messagebox.showerror("LAN — PUSH", f"Données locales invalides :\n{exc}", parent=self)
            return
        counts = (
            f"{len(payload['settings'])} réglage(s), {len(payload['profiles'])} profil(s), "
            f"{len(payload['history'])} entrée(s) d'historique."
        )
        if not messagebox.askyesno(
            "LAN — PUSH (envoi explicite)",
            f"Pair : {host}:{port}\n\nDonnées envoyées : {counts}\n\n"
            "Le pair remplacera ses réglages, profils et son historique après "
            "sauvegarde préalable. Aucun envoi automatique, aucun journal ni secret.\n"
            "Confirmer l'envoi ?",
            parent=self,
        ):
            log("LAN : push annulé par l'utilisateur.")
            self._record_permission(
                permission_log.EVENT_LAN, "Envoi LAN refusé",
                f"{host}:{port}", permission_log.STATUS_REFUSED,
            )
            return
        self._record_permission(
            permission_log.EVENT_LAN, "Envoi LAN autorisé (push)",
            f"{host}:{port}", permission_log.STATUS_DONE,
        )
        try:
            lan_sync.push(host, port, token, payload)
        except Exception as exc:
            log(f"LAN : push impossible ({exc})", "WARNING")
            messagebox.showerror("LAN — PUSH", f"Envoi impossible :\n{exc}", parent=self)
            return
        messagebox.showinfo("LAN — PUSH", f"Envoi accepté par {host}:{port}.", parent=self)
        log(f"LAN : push accepté par {host}:{port}.")

    def _export_preferences(self) -> None:
        """Exporte uniquement les préférences utilisateur (jamais le journal)."""
        target = filedialog.asksaveasfilename(
            parent=self,
            title="Exporter les préférences",
            defaultextension=".json",
            initialfile="the_golden_clean_preferences.json",
            filetypes=(("Fichiers JSON", "*.json"), ("Tous les fichiers", "*.*")),
        )
        if not target:
            return
        try:
            result = preferences_io.export_preferences(target)
            names = ", ".join(result["files"]) or "aucun fichier"
            messagebox.showinfo(
                "Export préférences",
                f"Export terminé et signé (HMAC local) : {names}.\n\n{target}\n\n"
                "Journal, backups, historique et clé de signature exclus.",
                parent=self,
            )
        except Exception as exc:
            log(f"Export préférences échoué : {exc}", "WARNING")
            messagebox.showerror("Export", f"Impossible d'exporter : {exc}", parent=self)

    def _import_preferences(self) -> None:
        """Import validé, sauvegarde préalable et confirmation explicite."""
        source = filedialog.askopenfilename(
            parent=self,
            title="Importer les préférences",
            defaultextension=".json",
            filetypes=(("Fichiers JSON", "*.json"), ("Tous les fichiers", "*.*")),
        )
        if not source:
            return
        try:
            summary = preferences_io.describe_export(source)
        except ValueError as exc:
            log(f"Import préférences refusé : {exc}", "WARNING")
            messagebox.showerror("Import", f"Fichier invalide :\n{exc}", parent=self)
            return
        files = ", ".join(summary["files"])
        signature = summary.get("signature", {})
        signed_ok = bool(signature.get("valid"))
        if not signed_ok:
            reason = str(signature.get("reason", "signature absente"))
            log(f"Import préférences : signature non vérifiée ({reason}).", "WARNING")
            if not messagebox.askyesno(
                "Signature NON VÉRIFIÉE",
                f"{reason}\n\n"
                "Ce fichier n'est pas un export signé reconnu par ce PC : il a pu "
                "être modifié ou provient d'une version ancienne. La clé de "
                "signature n'est jamais affichée ni exportée.\n\n"
                "N'importer que si tu fais confiance à ce fichier.\n\n"
                "Importer quand même ?",
                parent=self,
            ):
                log("Import préférences refusé : signature non confirmée.")
                self._record_permission(
                    permission_log.EVENT_IMPORT,
                    "Import non signé refusé",
                    f"{Path(source).name} · {reason[:120]}",
                    permission_log.STATUS_REFUSED,
                )
                return
        if not messagebox.askyesno(
            "Importer les préférences",
            f"Fichier : {source}\n\nFichiers concernés : {files}\n\n"
            "Les fichiers actuels seront copiés dans "
            "%APPDATA%\\The Golden Clean\\backups avant écrasement.\n"
            "Les clés inconnues sont conservées.\n\nConfirmer l'import ?",
            parent=self,
        ):
            log("Import préférences annulé par l'utilisateur.")
            return
        try:
            result = preferences_io.import_preferences(
                source, allow_unsigned=not signed_ok
            )
            if not signed_ok:
                self._record_permission(
                    permission_log.EVENT_IMPORT,
                    "Import non signé accepté",
                    f"{Path(source).name} · {reason[:120]}",
                )
        except Exception as exc:
            log(f"Import préférences échoué : {exc}", "WARNING")
            messagebox.showerror("Import", f"Import impossible :\n{exc}", parent=self)
            return
        # Resynchronise l'état mémoire avec les fichiers importés.
        self.preferences = settings.load()
        self.auto_clean_var.set(bool(self.preferences.get("auto_clean", False)))
        self.low_ink = settings.get_low_ink()
        self.low_ink_var.set(self.low_ink)
        self.performance_mode = settings.get_performance_mode()
        self.performance_var.set(self.performance_mode)
        self.high_contrast = settings.get_high_contrast()
        self.dyslexia_mode = settings.get_dyslexia_mode()
        self.sound_enabled = settings.get_sound_enabled()
        self.compact_mode = settings.get_compact_mode()
        self.font_scale = settings.get_font_scale()
        self.custom_colors = settings.get_custom_colors()
        self.kiosk_mode = settings.get_kiosk_mode()
        self.language = settings.get_language()
        self.dashboard_order = settings.get_dashboard_order()
        self.session.config = settings.get_session_timer()
        self.session.reload()
        modernui.set_low_ink(self.low_ink)
        modernui.set_performance_mode(self.performance_mode)
        modernui.set_high_contrast(self.high_contrast)
        desktop_widgets.set_low_ink(self.low_ink)
        desktop_widgets.set_performance_mode(self.performance_mode)
        desktop_widgets.set_high_contrast(self.high_contrast)
        self.favorite_task_ids = favorites.load([task.id for task in cleaner.get_tasks()])
        self._refresh_suggestions()  # étiquettes importées reflétées immédiatement
        theme.apply_theme()  # reconstruction différée avec les mêmes gardes
        i18n.set_language(self.language)  # reconstruit aussi les libellés traduits
        messagebox.showinfo(
            "Import préférences",
            f"Import réussi : {', '.join(result['files'])}.\n"
            f"Sauvegarde : {result['backup_dir']}\n\n"
            "Redémarre l'application pour recharger tous les widgets bureau.",
            parent=self,
        )

    # ==================================================================
    # 5.2.0 — rapport HTML local et benchmark intégré
    # ==================================================================
    def _export_html_report(self) -> None:
        """Génère un rapport HTML autonome, sans appel réseau ni envoi de données."""
        target = filedialog.asksaveasfilename(
            parent=self,
            title="Générer un rapport HTML local",
            defaultextension=".html",
            initialfile=f"the_golden_clean_rapport_{VERSION}.html",
            filetypes=(("Fichiers HTML", "*.html"), ("Tous les fichiers", "*.*")),
        )
        if not target:
            return
        try:
            include = bool(getattr(self, "benchmark_include_var", None) and self.benchmark_include_var.get())
            results = list(self.benchmark_results) if include and self.benchmark_results else None
            info = html_report.write_report(
                target, snapshot=self.monitor_service.snapshot(), benchmark_results=results
            )
        except Exception as exc:
            log(f"Rapport HTML impossible : {exc}", "WARNING")
            messagebox.showerror("Rapport HTML", f"Génération impossible :\n{exc}", parent=self)
            return
        messagebox.showinfo(
            "Rapport HTML local",
            f"Rapport généré :\n{info['target']}\n\n"
            "Données réelles de ce PC, CSS intégré, aucun script, aucun appel réseau.\n"
            "Aucune donnée n'a été envoyée.",
            parent=self,
        )

    @staticmethod
    def _benchmark_rows(results: list[dict]) -> list[dict]:
        """Convertit des mesures réelles en lignes affichables (aucun score inventé)."""
        rows: list[dict] = []
        for item in results:
            test = str(item.get("test", ""))
            if test in ("write", "read"):
                rows.append(
                    {
                        "test": "Écriture" if test == "write" else "Lecture",
                        "param": f"{item.get('size_mb', '')} Mo",
                        "duree": f"{item.get('seconds', '')} s",
                        "debit": f"{item.get('mb_per_second', '')} Mo/s",
                        "detail": f"{item.get('bytes', '')} octets",
                    }
                )
            elif test == "cpu":
                rows.append(
                    {
                        "test": "CPU",
                        "param": f"{item.get('iterations', '')} itérations",
                        "duree": f"{item.get('seconds', '')} s",
                        "debit": f"{item.get('iterations_per_second', '')} it/s",
                        "detail": f"checksum {item.get('checksum', '')}",
                    }
                )
            elif test == "memory":
                rows.append(
                    {
                        "test": "Mémoire",
                        "param": f"{item.get('used_percent', '')} % utilisés",
                        "duree": "—",
                        "debit": "—",
                        "detail": (
                            f"total {item.get('total_bytes', '')} · "
                            f"disponible {item.get('available_bytes', '')} · "
                            f"swap {item.get('swap_total_bytes', '')} octets"
                        ),
                    }
                )
            else:
                rows.append(
                    {
                        "test": "Erreur", "param": str(item.get("size_mb", "")),
                        "duree": "—", "debit": "—", "detail": item.get("detail", ""),
                    }
                )
        return rows

    def _start_benchmark(self) -> None:
        """Lance le micro-benchmark dans un thread ; l'UI reste réactive."""
        if self.benchmark_running:
            messagebox.showinfo("Occupé", "Benchmark déjà en cours.", parent=self)
            return
        if self.cleaning_running or self.duplicate_scanning:
            messagebox.showinfo(
                "Occupé", "Nettoyage ou analyse en cours : benchmark différé.", parent=self
            )
            return
        self.benchmark_results = []
        if self._alive(getattr(self, "benchmark_list", None)):
            self.benchmark_list.set_rows([])
        runner = benchmark.BenchmarkRunner()
        self.benchmark_runner = runner
        self.benchmark_running = True
        if self._alive(getattr(self, "benchmark_start_button", None)):
            self.benchmark_start_button.configure(state="disabled")
        if self._alive(getattr(self, "benchmark_cancel_button", None)):
            self.benchmark_cancel_button.configure(state="normal")
        self._benchmark_progress(0, "Préparation du fichier temporaire…")
        log("Benchmark : démarrage (16 / 64 / 256 Mo, boucle CPU, mémoire).")

        def worker() -> None:
            try:
                results = runner.run(
                    progress=lambda pct, message: self.after(
                        0, lambda p=pct, m=message: self._benchmark_progress(p, m)
                    )
                )
                cancelled = runner.cancelled
                self.after(0, lambda: self._benchmark_done(results, cancelled))
            except Exception as exc:
                log(f"Benchmark interrompu : {exc}", "WARNING")
                self.after(0, lambda: self._benchmark_fail(str(exc)))

        threading.Thread(target=worker, daemon=True, name="TGC-Benchmark").start()

    def _cancel_benchmark(self) -> None:
        if self.benchmark_runner is not None:
            self.benchmark_runner.cancel()
            self._benchmark_progress(
                getattr(self, "benchmark_last_pct", 0), "Annulation demandée…"
            )

    def _benchmark_progress(self, pct: int, message: str) -> None:
        value = max(0, min(100, int(pct)))
        self.benchmark_last_pct = value
        bar = getattr(self, "benchmark_progress", None)
        if self._alive(bar):
            bar.set(value / 100.0)
        label = getattr(self, "benchmark_status", None)
        if self._alive(label):
            label.configure(text=f"{value} % — {str(message)[:160]}")
        button = getattr(self, "benchmark_cancel_button", None)
        if value >= 100 and self._alive(button):
            button.configure(state="disabled")

    def _benchmark_done(self, results: list[dict], cancelled: bool) -> None:
        self.benchmark_running = False
        self.benchmark_runner = None
        self.benchmark_results = list(results)
        if self._alive(getattr(self, "benchmark_start_button", None)):
            self.benchmark_start_button.configure(state="normal")
        if self._alive(getattr(self, "benchmark_cancel_button", None)):
            self.benchmark_cancel_button.configure(state="disabled")
        if self._alive(getattr(self, "benchmark_list", None)):
            self.benchmark_list.set_rows(self._benchmark_rows(self.benchmark_results))
        self._benchmark_progress(
            100,
            "Annulé — fichier temporaire supprimé." if cancelled
            else "Terminé — fichier temporaire supprimé.",
        )

    def _benchmark_fail(self, detail: str) -> None:
        self.benchmark_running = False
        self.benchmark_runner = None
        if self._alive(getattr(self, "benchmark_start_button", None)):
            self.benchmark_start_button.configure(state="normal")
        if self._alive(getattr(self, "benchmark_cancel_button", None)):
            self.benchmark_cancel_button.configure(state="disabled")
        self._benchmark_progress(100, f"Échec : {detail[:120]}")
        messagebox.showerror("Benchmark", f"Mesure impossible :\n{detail}", parent=self)

    def _poll(self) -> None:
        """Lit le snapshot du thread de monitoring (jamais de calcul lourd ici)."""
        try:
            self.session.tick()
            self._refresh_session_timer_ui()
        except Exception as exc:
            log(f"Minuteur de session : {exc}", "WARNING")
        try:
            data = self.monitor_service.snapshot()
            ram_total_mb = max(1, data["ram_total"] / (1024 * 1024))

            self.cpu_card.update(data["cpu"], f"{data['process_count']} processus actifs")
            self.ram_card.update(
                data["ram"],
                f"{utils.format_size(data['ram_used'])} / {utils.format_size(data['ram_total'])}\n"
                f"Disque ↓ {utils.format_size(data['disk_read'])}/s  ↑ {utils.format_size(data['disk_write'])}/s",
            )
            self.gpu_card.update(
                data["gpu_usage"],
                f"{data['gpu_name'][:30]}\n{data['gpu_source']}",
                available=data["gpu_usage"] is not None,
            )
            self.net_card.update(data)
            self.header_stats.configure(
                text=f"CPU {data['cpu']:.0f}%   RAM {data['ram']:.0f}%"
            )
            self.clock.configure(text=data["time"] or datetime.now().strftime("%H:%M:%S"))
            self.admin_status.configure(
                text="ADMINISTRATEUR" if utils.is_admin() else "MODE UTILISATEUR"
            )
            self.live.configure(
                text=tr("● LIVE"),
                text_color=COLORS["green"] if self.poll_count % 2 == 0 else tint(COLORS["green"], 0.6),
            )

            if (
                self.current_view == "monitoring"
                and self.poll_count % 2 == 0
                and not modernui.PAINT_PAUSED
            ):
                rows = [
                    {
                        "name": item["name"],
                        "cpu": item["cpu"],
                        "memory": item["memory"] / (1024 * 1024),
                        "pid": str(item["pid"]),
                    }
                    for item in data["top"]
                ]
                self.top_list.set_rows(rows)
            if self.current_view == "processes" and self.auto_refresh.get() and self.poll_count % 3 == 0:
                self._refresh_processes()
            self.storage_scanner.sample_io()
            if (
                self.current_view == "storage"
                and self.poll_count % 2 == 0
                and not modernui.PAINT_PAUSED
            ):
                self._refresh_storage_ui()
            if self.usb_scanner.busy() or self.current_view == "storage":
                self._refresh_usb_ui()  # mises à jour progressives du scan USB
        except Exception as exc:
            log(f"Poll : {exc}", "WARNING")
        if getattr(self, "_pending_theme_rebuild", False):
            self._flush_pending_rebuild()  # y compris après un scan USB
        self.poll_count += 1
        self.after(self._ui_poll_ms(), self._poll)

    def _animate(self) -> None:
        if self.current_view == "monitoring" and not modernui.PAINT_PAUSED:
            for card in (self.cpu_card, self.ram_card, self.gpu_card):
                card.gauge.tick()
        self.after(self._ui_tick_ms(), self._animate)

    # ==================================================================
    # Processus
    # ==================================================================
    def _build_processes(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=1)

        toolbar = ctk.CTkFrame(parent, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        for text, command in (
            ("ACTUALISER", self._refresh_processes),
            ("TRI CPU", lambda: self._refresh_processes("cpu")),
            ("TRI RAM", lambda: self._refresh_processes("memory")),
            ("FERMER", self._terminate_selected),
            ("DÉTAILS", self._show_process_details),
        ):
            ctk.CTkButton(
                toolbar, text=text, height=32, font=FONT_SMALL,
                fg_color=COLORS["panel_light"], hover_color=COLORS["border"],
                command=command,
            ).pack(side="left", padx=(0, 6))
        ctk.CTkCheckBox(
            toolbar, text="AUTO", variable=self.auto_refresh, font=FONT_SMALL,
            checkbox_width=14, checkbox_height=14,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkEntry(
            toolbar, textvariable=self.process_search, placeholder_text="Rechercher…",
            width=170, height=32, font=FONT_SMALL,
        ).pack(side="right")
        previous_trace = getattr(self, "_search_trace", None)
        if previous_trace:
            try:
                self.process_search.trace_remove("write", previous_trace)
            except Exception:
                pass
        self._search_trace = self.process_search.trace_add("write", self._on_process_search_change)

        actions = ctk.CTkFrame(parent, fg_color="transparent")
        actions.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        for text, color, command in (
            ("LIBÉRER RAM >150 Mo", COLORS["green"], self._free_ram),
            ("TOUT FERMER (SAFE)", COLORS["orange"], self._close_all_safe),
            ("PROTÉGER LA SÉLECTION", COLORS["purple"], self._protect_selected),
            ("MES PROTÉGÉES", COLORS["accent"], self._open_whitelist),
        ):
            ctk.CTkButton(
                actions, text=text, height=30, font=FONT_SMALL,
                fg_color=tint(color, 0.15), hover_color=tint(color, 0.3),
                text_color=color, border_width=1, border_color=tint(color, 0.35),
                command=command,
            ).pack(side="left", padx=(0, 6))

        self.process_list = ModernList(
            parent,
            columns=[
                {"key": "name", "label": "PROCESSUS"},
                {"key": "cpu", "label": "CPU", "kind": "bar",
                 "width": 110, "max": 100, "color": COLORS["accent"], "suffix": "%"},
                {"key": "memory", "label": "MÉMOIRE", "kind": "bar",
                 "width": 150, "max": 1024, "color": COLORS["green"], "suffix": "Mo"},
                {"key": "pid", "label": "PID", "width": 70},
                {"key": "protected", "label": "SÉCURITÉ", "kind": "dot", "width": 70},
            ],
            row_height=36, height=400,
            on_select=lambda row: setattr(self, "selected_process", row.get("_item")),
            on_double=self._show_process_details,
        )
        self.process_list.grid(row=2, column=0, sticky="nsew")
        self.process_status = ctk.CTkLabel(
            parent, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.process_status.grid(row=3, column=0, sticky="w", pady=(6, 0))

    def _on_process_search_change(self, *_args) -> None:
        """Debounce : on ne recalcule la liste qu'après une pause de frappe."""
        if getattr(self, "_search_timer", None):
            try:
                self.after_cancel(self._search_timer)
            except Exception:
                pass
        self._search_timer = self.after(self._search_debounce_ms(), self._refresh_processes)

    def _refresh_processes(self, sort_by: str = "memory") -> None:
        """Lit le snapshot du thread : aucun scan disque/CPU dans l'interface."""
        try:
            snapshot = self.monitor_service.snapshot()
            items = [
                SimpleNamespace(
                    pid=item["pid"],
                    name=item["name"],
                    cpu=item["cpu"],
                    memory_mb=item["memory"] / (1024 * 1024),
                    protected=item["protected"],
                )
                for item in snapshot["all_processes"]
            ]
            query = self.process_search.get().strip().lower()
            if query:
                items = [item for item in items if query in item.name.lower()]
            if sort_by == "cpu":
                items.sort(key=lambda item: item.cpu, reverse=True)
            elif sort_by == "name":
                items.sort(key=lambda item: item.name.lower())
            else:
                items.sort(key=lambda item: item.memory_mb, reverse=True)
            rows = [
                {
                    "name": item.name,
                    "cpu": item.cpu,
                    "memory": item.memory_mb,
                    "pid": str(item.pid),
                    "protected": COLORS["green"] if item.protected else shade(COLORS["border"], 1.6),
                    "_item": item,
                }
                for item in items
            ]
            self.process_list.set_rows(rows)
            self.process_status.configure(
                text=f"{len(items)} processus  ·  vert = système, sécurité ou appli protégée"
            )
        except Exception as exc:
            log(f"Processus : {exc}", "WARNING")

    def _terminate_selected(self) -> None:
        item = self.selected_process
        if not item:
            messagebox.showinfo("Sélection", "Sélectionne un processus.")
            return
        if item.protected:
            messagebox.showwarning("Protégé", "Ce processus est protégé — fermeture refusée.")
            return
        if not messagebox.askyesno(
            "Fermer", f"Fermer « {item.name} » (PID {item.pid}) ?\n\n"
            "Données non enregistrées potentiellement perdues."
        ):
            return
        ok, message = processes.terminate_process(item.pid)
        self._refresh_processes()
        messagebox.showinfo("Résultat", ("OK — " if ok else "Échec — ") + message)

    def _free_ram(self) -> None:
        candidates = processes.collect_safe_processes(min_memory_mb=150.0)
        if not candidates:
            messagebox.showinfo("RAM", "Aucune application libérable au-dessus de 150 Mo.")
            return
        names = "\n".join(f"• {name} ({memory:.0f} Mo)" for _, name, memory in candidates[:12])
        if not messagebox.askyesno(
            "Libérer la RAM",
            f"{len(candidates)} application(s) concernée(s) :\n{names}\n\n"
            "Système, sécurité et applis protégées exclus. Continuer ?",
        ):
            return
        results = processes.terminate_many(candidates)
        self._refresh_processes()
        self._report("RAM libérée", results)

    def _close_all_safe(self) -> None:
        candidates = processes.collect_safe_processes(min_memory_mb=0.0)
        if not candidates:
            messagebox.showinfo("Aucune cible", "Aucune application fermable en sécurité.")
            return
        names = "\n".join(f"• {name}" for _, name, _ in candidates[:15])
        if not messagebox.askyesno(
            "Fermeture sûre",
            f"{len(candidates)} application(s) vont être fermées :\n{names}"
            + ("\n…" if len(candidates) > 15 else "")
            + "\n\nEnregistre tes documents avant de continuer.\n"
            "Windows et la sécurité restent intacts.\n\nContinuer ?",
        ):
            return
        results = processes.terminate_many(candidates)
        self._refresh_processes()
        self._report("Applications fermées", results)

    def _report(self, title: str, results: list[tuple[bool, str]]) -> None:
        ok = sum(1 for success, _ in results if success)
        messagebox.showinfo(
            title,
            f"{ok} fermé(s) avec succès.\n{len(results) - ok} ignoré(s) ou déjà fermé(s).",
        )

    def _protect_selected(self) -> None:
        item = self.selected_process
        if not item:
            messagebox.showinfo("Sélection", "Sélectionne un processus.")
            return
        protection.add(item.name)
        self._refresh_processes()
        messagebox.showinfo(
            "Protégée", f"« {item.name} » ne sera plus jamais fermée automatiquement."
        )

    def _show_process_details(self, row=None) -> None:
        item = self.selected_process
        if not item:
            messagebox.showinfo("Sélection", "Sélectionne un processus.")
            return
        details = processes.get_details(item.pid)
        messagebox.showinfo(
            "Détails", "\n".join(f"{key} : {value}" for key, value in details.items())
        )

    def _open_whitelist(self) -> None:
        window = ctk.CTkToplevel(self)
        window.title("Applications protégées — The Golden Clean")
        window.geometry("440x440")
        window.transient(self)
        window.grab_set()
        ctk.CTkLabel(
            window, text="APPLICATIONS TOUJOURS GARDÉES",
            font=FONT_H2, text_color=COLORS["text"],
        ).pack(pady=(20, 4))
        ctk.CTkLabel(
            window, text="Exclues de toute fermeture automatique.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
        ).pack(pady=(0, 14))
        scroll = ctk.CTkScrollableFrame(window, fg_color=COLORS["panel"], corner_radius=12)
        scroll.pack(fill="both", expand=True, padx=18)

        def rebuild() -> None:
            for child in list(scroll.winfo_children()):
                child.destroy()
            names = sorted(protection.load_whitelist())
            if not names:
                ctk.CTkLabel(
                    scroll, text="Aucune application protégée.",
                    font=FONT_SMALL, text_color=COLORS["text_muted"],
                ).pack(pady=24)
            for name in names:
                row = ctk.CTkFrame(scroll, fg_color=COLORS["panel_light"], corner_radius=8)
                row.pack(fill="x", padx=6, pady=3)
                ctk.CTkLabel(
                    row, text=name, font=FONT_BODY,
                    text_color=COLORS["text"], anchor="w",
                ).pack(side="left", padx=12, pady=8)
                ctk.CTkButton(
                    row, text="RETIRER", width=70, height=24, font=FONT_SMALL,
                    fg_color=tint(COLORS["danger"], 0.2),
                    text_color=COLORS["danger"],
                    command=lambda item=name: (protection.remove(item), rebuild()),
                ).pack(side="right", padx=8)

        rebuild()
        ctk.CTkButton(
            window, text="FERMER", height=34,
            command=lambda: (window.grab_release(), window.destroy()),
        ).pack(pady=16)

    # ==================================================================
    # Nettoyage
    # ==================================================================
    def _build_cleaning(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=3)
        parent.grid_columnconfigure(1, weight=2)
        parent.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(
            parent, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        left.grid(row=0, column=0, sticky="nsew")
        left.grid_rowconfigure(3, weight=1)
        controls = ctk.CTkFrame(left, fg_color="transparent")
        controls.grid(row=0, column=0, sticky="ew", padx=14, pady=12)
        ctk.CTkButton(
            controls, text="ASSISTANT GUIDÉ", height=28, width=130, font=FONT_SMALL,
            fg_color=tint(COLORS["green"], 0.2), text_color=COLORS["green"],
            border_width=1, border_color=tint(COLORS["green"], 0.45),
            command=self._open_guided_assistant,
        ).pack(side="right", padx=(0, 8))
        for text, command in (
            ("SÛR", lambda: self._select_tasks(default_only=True)),
            ("TOUT", lambda: self._select_tasks()),
            ("RIEN", lambda: self._select_tasks(none=True)),
        ):
            ctk.CTkButton(
                controls, text=text, height=28, width=64, font=FONT_SMALL,
                fg_color=COLORS["panel_light"], hover_color=COLORS["border"],
                command=command,
            ).pack(side="left", padx=(0, 6))
        self.labels_button = ctk.CTkButton(
            controls, text=tr("PERSONNALISER LES ÉTIQUETTES"), height=28,
            width=190, font=FONT_SMALL, anchor=rtl_anchor(),
            fg_color=COLORS["panel_light"], hover_color=COLORS["border"],
            text_color=COLORS["text"], command=self._open_label_dialog,
        )
        self.labels_button.pack(side="left", padx=(0, 6))
        self.quick_clean_button = ctk.CTkButton(
            controls, text="TOUT NETTOYER (SÛR)", height=28, font=FONT_SMALL,
            fg_color=tint(COLORS["accent"], 0.18), text_color=COLORS["accent"],
            border_width=1, border_color=tint(COLORS["accent"], 0.45),
            command=self._quick_full_clean,
        )
        self.quick_clean_button.pack(side="right")

        # 5.7.0 — favoris : deux actions limitées aux seules tâches étoilées.
        favorite_bar = ctk.CTkFrame(left, fg_color="transparent")
        favorite_bar.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 6))
        ctk.CTkLabel(
            favorite_bar, text=tr("FAVORIS"), font=FONT_H3,
            text_color=COLORS["accent"], anchor=rtl_anchor(),
        ).pack(side="left", padx=(0, 8))
        for label, selected in (
            (tr("TOUT COCHER (FAVORIS)"), True),
            (tr("TOUT DÉCOCHER (FAVORIS)"), False),
        ):
            ctk.CTkButton(
                favorite_bar, text=label, height=26, font=FONT_SMALL,
                fg_color=COLORS["panel_light"], hover_color=COLORS["border"],
                text_color=COLORS["text"], anchor=rtl_anchor(),
                command=lambda value=selected: self._select_favorites(value),
            ).pack(side="left", padx=(0, 6))
        self.favorite_count_label = ctk.CTkLabel(
            favorite_bar, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="e",
        )
        self.favorite_count_label.pack(side="right")

        # 5.8.0 — suggestions contextuelles : données réelles, aucune action auto.
        suggestion_card = ctk.CTkFrame(
            left, fg_color=COLORS["panel_light"], corner_radius=10,
            border_width=1, border_color=COLORS["border"],
        )
        suggestion_card.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 6))
        suggestion_head = ctk.CTkFrame(suggestion_card, fg_color="transparent")
        suggestion_head.pack(fill="x", padx=8, pady=(6, 2))
        ctk.CTkLabel(
            suggestion_head, text=tr("SUGGESTIONS CONTEXTUELLES"), font=FONT_H3,
            text_color=COLORS["accent"], anchor=rtl_anchor(),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            suggestion_head, text=tr("ACTUALISER LES SUGGESTIONS"), height=28,
            width=180, font=FONT_SMALL, anchor=rtl_anchor(),
            fg_color=COLORS["panel"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], command=self._refresh_suggestions,
        ).pack(side="left", padx=(0, 6))
        self.suggestion_select_button = ctk.CTkButton(
            suggestion_head, text="COCHER (SÉLECTION SEULEMENT)", height=28,
            width=190, font=FONT_SMALL, anchor=rtl_anchor(),
            fg_color=COLORS["panel"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["accent"], command=self._apply_suggestion_selection,
        )
        self.suggestion_select_button.pack(side="left")
        self.suggestion_ignore_button = ctk.CTkButton(
            suggestion_head, text="IGNORER CES SUGGESTIONS", height=28,
            width=170, font=FONT_SMALL, anchor=rtl_anchor(),
            fg_color=COLORS["panel"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text_muted"], command=self._ignore_suggestions,
        )
        self.suggestion_ignore_button.pack(side="left", padx=(6, 0))
        attach_tooltip(
            self.suggestion_select_button,
            "Coche les cases des tâches suggérées : aucun nettoyage n'est lancé.",
        )
        self.suggestion_box = ctk.CTkTextbox(
            suggestion_card, height=92, font=FONT_SMALL, wrap="word",
            fg_color=COLORS["bg"], text_color=COLORS["text_muted"],
        )
        self.suggestion_box.pack(fill="x", padx=8, pady=(2, 8))
        self.suggestion_box.configure(state="disabled")

        self.task_list = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.task_list.grid(row=3, column=0, sticky="nsew", padx=8, pady=(0, 10))

        right = ctk.CTkFrame(
            parent, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        right.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        right.grid_rowconfigure(6, weight=1)
        ctk.CTkLabel(
            right, text="EXÉCUTION", font=FONT_H3, text_color=COLORS["text"]
        ).pack(anchor="w", padx=16, pady=(16, 6))
        self.clean_status = ctk.CTkLabel(
            right, text="PRÊT.", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.clean_status.pack(fill="x", padx=16)
        self.clean_progress = ctk.CTkProgressBar(
            right, height=8, progress_color=COLORS["accent"], fg_color=COLORS["border"]
        )
        self.clean_progress.set(0)
        self.clean_progress.pack(fill="x", padx=16, pady=(10, 6))
        self.clean_button = ctk.CTkButton(
            right, text=tr("NETTOYER LA SÉLECTION"), height=42,
            anchor=rtl_anchor(), font=FONT_BODY,
            fg_color=COLORS["accent"], hover_color=tint(COLORS["accent"], 0.8),
            text_color=COLORS["bg"], command=self._clean_selected,
        )
        self.clean_button.pack(fill="x", padx=16, pady=(8, 4))
        self.estimate_button = ctk.CTkButton(
            right, text="ESTIMER LA TAILLE", height=30, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], hover_color=COLORS["border"],
            command=self._estimate_sizes,
        )
        self.estimate_button.pack(fill="x", padx=16, pady=(4, 6))

        # 5.8.0 — push-to-talk : une phrase à la fois, jamais d'écoute continue.
        voice_row = ctk.CTkFrame(right, fg_color="transparent")
        voice_row.pack(fill="x", padx=16, pady=(2, 4))
        self.voice_button = ctk.CTkButton(
            voice_row, text=tr("ÉCOUTER"), height=32, width=110, font=FONT_SMALL,
            fg_color=tint(COLORS["green"], 0.2), border_width=1,
            border_color=tint(COLORS["green"], 0.45), text_color=COLORS["green"],
            command=self._voice_listen,
        )
        self.voice_button.pack(side="left", padx=(0, 8))
        self.voice_status = ctk.CTkLabel(
            voice_row, text="", font=FONT_SMALL, wraplength=250,
            text_color=COLORS["text_muted"], anchor="w", justify="left",
        )
        self.voice_status.pack(side="left", fill="x", expand=True)
        attach_tooltip(self.voice_button, voice.COMMAND_HELP)
        self._refresh_voice_ui()

        # Profils : seulement une sélection enregistrée, jamais un lancement.
        profile_card = ctk.CTkFrame(
            right, fg_color=COLORS["panel_light"], corner_radius=10,
            border_width=1, border_color=COLORS["border"],
        )
        profile_card.pack(fill="x", padx=16, pady=(4, 6))
        ctk.CTkLabel(
            profile_card, text="PROFILS DE NETTOYAGE", font=FONT_H3,
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=10, pady=(8, 4))
        name_row = ctk.CTkFrame(profile_card, fg_color="transparent")
        name_row.pack(fill="x", padx=10, pady=(0, 4))
        self.profile_name_var = ctk.StringVar(value="")
        ctk.CTkEntry(
            name_row, textvariable=self.profile_name_var, height=32, font=FONT_SMALL,
            placeholder_text="Nom du profil",
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(
            name_row, text="ENREGISTRER", height=32, font=FONT_SMALL,
            fg_color=COLORS["accent"], hover_color=tint(COLORS["accent"], 0.8),
            text_color=COLORS["bg"], command=self._save_profile_from_ui,
        ).pack(side="right")
        choice_row = ctk.CTkFrame(profile_card, fg_color="transparent")
        choice_row.pack(fill="x", padx=10, pady=(0, 8))
        self.profile_choice = ctk.StringVar(value="")
        self.profile_combo = ctk.CTkComboBox(
            choice_row, variable=self.profile_choice, values=["(aucun profil)"],
            state="readonly", height=32, font=FONT_SMALL,
        )
        self.profile_combo.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(
            choice_row, text="APPLIQUER", height=32, width=88, font=FONT_SMALL,
            fg_color=COLORS["panel"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["accent"], command=self._apply_selected_profile,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            choice_row, text="SUPPRIMER", height=32, width=88, font=FONT_SMALL,
            fg_color=COLORS["panel"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["danger"], command=self._delete_selected_profile,
        ).pack(side="right")
        self.freed_chart = FreedChart(right, height=96)
        self.freed_chart.pack(fill="x", padx=16, pady=(2, 8))
        self.freed_chart.refresh()
        self.auto_clean_var = ctk.BooleanVar(
            value=bool(self.preferences.get("auto_clean", False))
        )
        self.auto_clean_check = ctk.CTkCheckBox(
            right, text="NETTOYAGE SÛR AU DÉMARRAGE",
            variable=self.auto_clean_var, font=FONT_SMALL,
            checkbox_width=16, checkbox_height=16,
            fg_color=COLORS["accent"], command=self._toggle_auto_clean,
        )
        self.auto_clean_check.pack(anchor="w", padx=16, pady=(0, 8))
        self.result_box = ctk.CTkTextbox(
            right, font=FONT_MONO, fg_color=COLORS["bg"], text_color=COLORS["text_muted"]
        )
        self.result_box.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.result_box.insert("1.0", "Les résultats apparaîtront ici.\n")
        self.result_box.configure(state="disabled")
        self._populate_tasks()
        self._refresh_profiles()
        self._refresh_suggestions()

    def _populate_tasks(self) -> None:
        """Affiche les favoris en haut, puis toutes les tâches (étoile incluse)."""
        for child in list(self.task_list.winfo_children()):
            child.destroy()
        self.cleaning_vars.clear()
        self.task_size_labels.clear()
        tasks = cleaner.get_tasks()
        known_ids = [task.id for task in tasks]
        self.favorite_task_ids = favorites.load(known_ids)
        label = getattr(self, "favorite_count_label", None)
        if self._alive(label):
            label.configure(text=f"{len(self.favorite_task_ids)} favori(s)")
        if self.favorite_task_ids:
            section = ctk.CTkFrame(self.task_list, fg_color="transparent")
            section.pack(fill="x", padx=4, pady=(2, 4))
            ctk.CTkLabel(
                section, text="★  " + tr("FAVORIS"), font=FONT_H3,
                text_color=COLORS["accent"], anchor="w",
            ).pack(anchor="w", padx=6)
            for task in tasks:
                if task.id in self.favorite_task_ids:
                    self._build_task_row(section, task, show_size=False)
            ctk.CTkLabel(
                self.task_list, text="TOUTES LES TÂCHES", font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="w",
            ).pack(fill="x", padx=10, pady=(6, 2))
        for task in tasks:
            self._build_task_row(self.task_list, task, show_size=True)

    def _build_task_row(self, container, task, show_size: bool) -> None:
        """Une ligne de tâche : étoile, case à cocher, libellés réels."""
        favorite = task.id in self.favorite_task_ids
        row = ctk.CTkFrame(
            container, fg_color=COLORS["panel_light"], corner_radius=10
        )
        row.pack(fill="x", padx=4, pady=3)
        variable = self.cleaning_vars.get(task.id)
        if variable is None:
            variable = ctk.BooleanVar(value=task.enabled_by_default)
            self.cleaning_vars[task.id] = variable
        top = ctk.CTkFrame(row, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 0))
        star = ctk.CTkButton(
            top, text="★" if favorite else "☆", width=26, height=22,
            font=FONT_SMALL, fg_color="transparent", hover_color=COLORS["border"],
            text_color=COLORS["accent"] if favorite else COLORS["text_muted"],
            command=lambda task_id=task.id: self._toggle_favorite(task_id),
        )
        star.pack(side="left", padx=(0, 2))
        attach_tooltip(
            star,
            "Ajouter ou retirer cette tâche des favoris (whitelist inchangée).",
        )
        ctk.CTkCheckBox(
            top, text="", variable=variable, width=22,
            checkbox_width=18, checkbox_height=18,
            fg_color=COLORS["accent"], hover_color=tint(COLORS["accent"], 0.7),
        ).pack(side="left")
        display_name, _label_color = task_labels.label_for(task)
        ctk.CTkLabel(
            top, text=display_name, font=FONT_BODY,
            text_color=COLORS["text"], anchor="w",
        ).pack(side="left", padx=(6, 0))
        badge = "ADMIN" if task.requires_admin else ("OPT." if task.caution else "")
        if badge:
            ctk.CTkLabel(
                top, text=badge, font=FONT_SMALL,
                text_color=COLORS["orange"] if task.caution else COLORS["info"],
            ).pack(side="right")
        ctk.CTkLabel(
            row, text=task.description, font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w", justify="left",
        ).pack(fill="x", padx=62, pady=(1, 0))
        if show_size:
            category_name, category_color = task_labels.category_for(
                task.category, COLORS[CATEGORY_ROLES.get(task.category, "accent")]
            )
            size_label = ctk.CTkLabel(
                row, text=category_name, font=FONT_SMALL,
                text_color=category_color, anchor="w",
            )
            size_label.pack(fill="x", padx=62, pady=(1, 8))
            self.task_size_labels[task.id] = size_label

    def _toggle_favorite(self, task_id: str) -> None:
        """Persiste l'étoile sans modifier la tâche, la whitelist ou la protection."""
        known_ids = [task.id for task in cleaner.get_tasks()]
        added = favorites.toggle(task_id, known_ids)
        self.favorite_task_ids = favorites.load(known_ids)
        log(f"Favori de nettoyage {'ajouté' if added else 'retiré'} : {task_id}")
        self._populate_tasks()
        if self.compact_mode:
            compact.apply_to(self, force=True)
        self._refresh_suggestions()

    def _select_favorites(self, selected: bool) -> None:
        """Coche ou décoche UNIQUEMENT les tâches favorites."""
        known_ids = [task.id for task in cleaner.get_tasks()]
        self.favorite_task_ids = favorites.load(known_ids)
        for task_id in self.favorite_task_ids:
            variable = self.cleaning_vars.get(task_id)
            if variable is not None:
                variable.set(selected)
        status = getattr(self, "clean_status", None)
        if self._alive(status):
            status.configure(
                text=(
                    f"{len(self.favorite_task_ids)} favori(s) coché(s)."
                    if selected else "Favoris décochés."
                )
            )

    def _select_tasks(self, default_only: bool = False, none: bool = False) -> None:
        for task in cleaner.get_tasks():
            variable = self.cleaning_vars.get(task.id)
            if variable is not None:
                variable.set(
                    False if none else (task.enabled_by_default if default_only else True)
                )

    # ------------------------------------------------------------------
    # 5.8.0 — suggestions contextuelles : aucune action automatique.
    # ------------------------------------------------------------------
    def _refresh_suggestions(self) -> None:
        box = getattr(self, "suggestion_box", None)
        if not self._alive(box):
            return
        tasks = cleaner.get_tasks()
        state = suggestions.build(tasks, self.favorite_task_ids)
        self.suggestion_state = state
        lines = [suggestions.summary_text(state), ""]
        for item in state["suggestions"]:
            lines.append(f"• {item['name']} — {item['reason']}")
        if not state["suggestions"]:
            lines.append("Aucune suggestion calculable à partir des données disponibles.")
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")
        button = getattr(self, "suggestion_select_button", None)
        if self._alive(button) and not self.emergency_active:
            button.configure(state="normal" if state["suggestions"] else "disabled")
        ignore = getattr(self, "suggestion_ignore_button", None)
        if self._alive(ignore) and not self.emergency_active:
            ignore.configure(state="normal" if state["suggestions"] else "disabled")

    def _apply_suggestion_selection(self) -> None:
        """Coche les suggestions : aucune tâche n'est exécutée ici."""
        if self.cleaning_running or self.emergency_active:
            messagebox.showinfo("Occupé", "Nettoyage ou arrêt d'urgence en cours : sélection impossible.", parent=self)
            return
        items = self.suggestion_state.get("suggestions", [])
        count = 0
        for item in items:
            variable = self.cleaning_vars.get(str(item.get("task_id", "")))
            if variable is not None:
                variable.set(True)
                suggestion_history.accept(item)
                count += 1
        status = getattr(self, "clean_status", None)
        if self._alive(status):
            status.configure(
                text=f"{count} suggestion(s) cochée(s) et journalisée(s) — aucun nettoyage lancé."
            )
        log(f"Sélection de {count} suggestion(s) : décision journalisée, aucune action automatique.", "DEBUG")

    def _ignore_suggestions(self) -> None:
        """Enregistre explicitement les suggestions ignorées, sans rien cocher."""
        if self.emergency_active:
            return
        items = self.suggestion_state.get("suggestions", [])
        for item in items:
            suggestion_history.ignore(item)
        status = getattr(self, "clean_status", None)
        if self._alive(status):
            status.configure(
                text=f"{len(items)} suggestion(s) ignorée(s) et journalisée(s) — aucune action."
            )
        log(f"{len(items)} suggestion(s) ignorée(s) explicitement (historique local).", "DEBUG")

    # ------------------------------------------------------------------
    # 5.8.0 — étiquettes : nom/couleur d'affichage, identifiants inchangés.
    # ------------------------------------------------------------------
    def _open_label_dialog(self) -> None:
        existing = getattr(self, "label_dialog", None)
        if self._alive(existing):
            try:
                existing.destroy()
            except Exception:
                pass
        tasks = cleaner.get_tasks()
        known_ids = [task.id for task in tasks]
        categories = list(dict.fromkeys(task.category for task in tasks))
        keys = (
            [task_labels.key_for_task(item) for item in self.favorite_task_ids]
            + known_ids
            + [task_labels.key_for_category(item) for item in categories]
        )
        keys = list(dict.fromkeys(key for key in keys if key))

        dialog = ctk.CTkToplevel(self)
        self.label_dialog = dialog
        dialog.title("Étiquettes personnalisées")
        dialog.geometry("540x430")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        ctk.CTkLabel(
            dialog, text="Nom et couleur d'affichage uniquement",
            font=FONT_H3, text_color=COLORS["text"],
        ).pack(pady=(18, 6))
        ctk.CTkLabel(
            dialog,
            text="Les identifiants techniques, les chemins et la whitelist "
                 "restent inchangés. Couleur au format #RRGGBB.",
            font=FONT_SMALL, text_color=COLORS["text_muted"], wraplength=480,
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 10))

        selected_key = ctk.StringVar(value=keys[0] if keys else "")
        name_var = ctk.StringVar(value="")
        color_var = ctk.StringVar(value="")
        status_var = ctk.StringVar(value="Sélectionne une tâche ou une catégorie.")
        ctk.CTkLabel(dialog, text="TÂCHE OU CATÉGORIE", font=FONT_SMALL,
                     text_color=COLORS["text"]).pack(anchor="w", padx=24)
        choice = ctk.CTkComboBox(
            dialog, variable=selected_key, values=keys, width=470, height=32,
            font=FONT_SMALL, state="readonly",
        )
        choice.pack(padx=24, pady=(2, 10))

        def load_selection(*_args) -> None:
            entry = task_labels.load(known_ids, categories).get(selected_key.get(), {})
            name_var.set(str(entry.get("name", "")))
            color_var.set(str(entry.get("color", "")))
            preview.configure(fg_color=entry.get("color") or COLORS["panel_light"])
            status_var.set(f"Clé d'affichage : {selected_key.get()}")

        choice.configure(command=load_selection)
        ctk.CTkLabel(dialog, text="NOM AFFICHÉ", font=FONT_SMALL,
                     text_color=COLORS["text"]).pack(anchor="w", padx=24)
        ctk.CTkEntry(
            dialog, textvariable=name_var, width=470, height=32, font=FONT_SMALL,
            placeholder_text=f"{config.MAX_LABEL_CHARS} caractères maximum",
        ).pack(padx=24, pady=(2, 10))
        ctk.CTkLabel(dialog, text="COULEUR #RRGGBB", font=FONT_SMALL,
                     text_color=COLORS["text"]).pack(anchor="w", padx=24)
        color_row = ctk.CTkFrame(dialog, fg_color="transparent")
        color_row.pack(fill="x", padx=24)
        preview = ctk.CTkButton(
            color_row, text="APERÇU", width=110, height=32, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], text_color=COLORS["text"],
            command=lambda: _pick_color(),
        )
        preview.pack(side="left", padx=(0, 8))
        ctk.CTkEntry(
            color_row, textvariable=color_var, width=200, height=32,
            font=FONT_SMALL, placeholder_text="#B78000",
        ).pack(side="left")

        def _refresh_preview(*_args) -> None:
            color = task_labels.normalize_color(color_var.get())
            preview.configure(fg_color=color or COLORS["panel_light"])

        def _pick_color() -> None:
            chosen = colorchooser.askcolor(
                parent=dialog, title="Couleur de l'étiquette",
                initialcolor=task_labels.normalize_color(color_var.get()) or COLORS["accent"],
            )
            if chosen and chosen[1]:
                color_var.set(str(chosen[1]))
                _refresh_preview()

        color_var.trace_add("write", _refresh_preview)

        def _save() -> None:
            key = selected_key.get()
            saved = task_labels.set_label(
                key, name_var.get(), color_var.get(), known_ids, categories
            )
            if key not in saved:
                messagebox.showwarning(
                    "Étiquette invalide",
                    "Nom ou couleur refusé : utilise au plus "
                    f"{config.MAX_LABEL_CHARS} caractères sans balise ni chemin, "
                    "et une couleur #RRGGBB valide.",
                    parent=dialog,
                )
                return
            self._populate_tasks()
            self._refresh_suggestions()
            if self.compact_mode:
                compact.apply_to(self, force=True)
            status_var.set(f"Étiquette enregistrée pour {key}.")
            log(f"Étiquette personnalisée enregistrée pour {key}.")

        def _reset() -> None:
            task_labels.clear_label(selected_key.get(), known_ids, categories)
            load_selection()
            self._populate_tasks()
            self._refresh_suggestions()
            if self.compact_mode:
                compact.apply_to(self, force=True)
            status_var.set(f"Étiquette d'origine rétablie pour {selected_key.get()}.")

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.pack(pady=(14, 4))
        for label, command in (
            ("ENREGISTRER", _save), ("RÉINITIALISER", _reset),
            (tr("ANNULER"), dialog.destroy),
        ):
            ctk.CTkButton(
                buttons, text=label, width=150, height=34, font=FONT_SMALL,
                command=command,
            ).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(dialog, textvariable=status_var, font=FONT_SMALL,
                     text_color=COLORS["text_muted"], wraplength=480).pack(pady=(6, 12))
        load_selection()

    # ------------------------------------------------------------------
    # 5.8.0 — commandes vocales : une phrase par clic, confirmation obligatoire.
    # ------------------------------------------------------------------
    def _refresh_voice_ui(self) -> None:
        button = getattr(self, "voice_button", None)
        status = getattr(self, "voice_status", None)
        if not self._alive(button):
            return
        available = voice.recognition_available()
        button.configure(state="normal" if available and not self.voice_busy else "disabled")
        if self._alive(status):
            status.configure(text=(
                self.voice_status_text or voice.COMMAND_HELP
            ) if available else (
                "Reconnaissance vocale indisponible : System.Speech ou moteur vocal "
                "absent. Bouton désactivé ; le clavier reste utilisable."
            ))

    def _voice_listen(self) -> None:
        if self.voice_busy:
            return
        if not voice.recognition_available():
            self.voice_status_text = (
                "Reconnaissance vocale indisponible sur cet appareil (aucun micro lu)."
            )
            self._refresh_voice_ui()
            return
        self.voice_busy = True
        self.voice_status_text = "Écoute en cours : prononce une seule commande…"
        self._refresh_voice_ui()

        def worker() -> None:
            text, error = voice.transcribe_once()
            try:
                self.after(0, lambda: self._voice_finish(text, error))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True, name="tgc-voice").start()

    def _voice_finish(self, text: str, error: str) -> None:
        self.voice_busy = False
        command = voice.parse_command(text) if not error else {"action": "unknown", "detail": error}
        if error:
            self.voice_status_text = error
            log(f"Commande vocale : {error}", "WARNING")
            self._refresh_voice_ui()
            return
        heard = str(command.get("heard", ""))
        self.voice_status_text = f"Compris : « {heard} » — {command.get('detail', '')}."
        action = command.get("action")
        if action == "stop":
            self.voice_status_text = "Écoute arrêtée. Aucune action lancée."
        elif action == "list_tasks":
            tasks = cleaner.get_tasks()
            labels = [
                f"{task_labels.label_for(task)[0]}{' ✓' if self.cleaning_vars.get(task.id) and self.cleaning_vars[task.id].get() else ''}"
                for task in tasks[:12]
            ]
            self.voice_status_text += (
                f" Tâches : {', '.join(labels)}"
                + (f" … et {len(tasks) - len(labels)} autre(s)." if len(tasks) > len(labels) else ".")
            )
        elif action == "analyze":
            self._estimate_sizes()
            self.voice_status_text += " Analyse en lecture seule lancée."
        elif action == "clean_cache":
            self._voice_confirm_cache()
        else:
            self.voice_status_text += " Commande non reconnue ; rien n'a été lancé."
        log(f"Commande vocale reçue : {action} (aucune action automatique).", "DEBUG")
        self._refresh_voice_ui()

    def _voice_confirm_cache(self) -> None:
        """Résumé exact puis confirmation explicite avant tout nettoyage vocal."""
        if self.cleaning_running:
            self.voice_status_text = (
                "Nettoyage déjà en cours : aucune action vocale supplémentaire."
            )
            return
        tasks = cleaner.get_tasks()
        selected = [task for task in tasks if task.id in voice.cache_task_ids(tasks)]
        if not selected:
            self.voice_status_text = (
                "Aucune tâche de cache sûre disponible : aucun nettoyage lancé."
            )
            return
        summary = "\n".join(
            f"• {task_labels.label_for(task)[0]} "
            f"(catégorie {task_labels.category_for(task.category)[0]})"
            for task in selected
        )
        detail = (
            f"Commande comprise : nettoyer le cache.\n\nRésumé exact :\n{summary}\n\n"
            f"Total : {len(selected)} tâche(s). Aucune taille n'est estimée dans ce résumé.\n"
            "Les fichiers verrouillés sont ignorés, la sécurité Windows est intacte.\n\n"
            "Nettoyer exactement ces tâches ?"
        )
        if messagebox.askyesno("Commande vocale — confirmation", detail, parent=self):
            self._start_cleaning(selected)
            self.voice_status_text = (
                f"Nettoyage confirmé : {len(selected)} tâche(s) lancée(s)."
            )
        else:
            self.voice_status_text = "Nettoyage refusé : aucune tâche lancée."

    # ------------------------------------------------------------------
    # Profils personnalisés : sélection uniquement, jamais d'exécution auto.
    # ------------------------------------------------------------------
    def _refresh_profiles(self) -> None:
        combo = getattr(self, "profile_combo", None)
        if not self._alive(combo):
            return
        names = [str(item["name"]) for item in clean_profiles.list_profiles()]
        current = str(self.profile_choice.get() or "")
        combo.configure(values=names or ["(aucun profil)"])
        if current in names:
            combo.set(current)
        else:
            combo.set(names[0] if names else "(aucun profil)")

    def _selected_task_ids(self) -> list[str]:
        return [
            task.id for task in cleaner.get_tasks()
            if self.cleaning_vars.get(task.id) is not None
            and self.cleaning_vars[task.id].get()
        ]

    def _save_profile_from_ui(self) -> None:
        name = str(self.profile_name_var.get() or "").strip()
        task_ids = self._selected_task_ids()
        if not task_ids:
            messagebox.showinfo(
                "Profil", "Coche au moins une tâche avant d'enregistrer un profil.",
                parent=self,
            )
            return
        try:
            clean_profiles.save_profile(name, task_ids)
        except ValueError as exc:
            messagebox.showerror("Profil", str(exc), parent=self)
            return
        self._refresh_profiles()
        self.profile_combo.set(name)
        self.clean_status.configure(
            text=f"PROFIL « {name} » ENREGISTRÉ — {len(task_ids)} tâche(s)."
        )
        messagebox.showinfo(
            "Profil",
            f"Profil « {name} » enregistré ({len(task_ids)} tâche(s)).\n"
            "Aucun nettoyage n'a été lancé.",
            parent=self,
        )

    def _apply_selected_profile(self) -> None:
        if self.cleaning_running:
            messagebox.showinfo("Occupé", "Nettoyage déjà en cours.", parent=self)
            return
        name = str(self.profile_choice.get() or "").strip()
        profile = clean_profiles.get_profile(name)
        if profile is None:
            messagebox.showinfo("Profil", "Sélectionne un profil enregistré.", parent=self)
            return
        task_ids = set(profile["task_ids"])
        for task in cleaner.get_tasks():
            self.cleaning_vars[task.id].set(task.id in task_ids)
        self.clean_status.configure(
            text=(
                f"PROFIL « {profile['name']} » APPLIQUÉ — {len(task_ids)} tâche(s) "
                "sélectionnée(s). Confirme pour nettoyer."
            )
        )
        log(f"Profil appliqué : {profile['name']} ({len(task_ids)} tâches) — aucun nettoyage lancé.")

    def _delete_selected_profile(self) -> None:
        name = str(self.profile_choice.get() or "").strip()
        if not name or not clean_profiles.get_profile(name):
            messagebox.showinfo("Profil", "Sélectionne un profil enregistré.", parent=self)
            return
        if not messagebox.askyesno(
            "Supprimer un profil",
            f"Supprimer définitivement le profil « {name} » ?\n\n"
            "Cette action est irréversible. Aucun nettoyage ne sera lancé.",
            parent=self,
        ):
            return
        clean_profiles.delete_profile(name)
        self._refresh_profiles()
        log(f"Profil supprimé depuis l'interface : {name}")

    def _performance_mode(self) -> None:
        """Un clic : libère la RAM, vide le cache DNS et les caches sûrs."""
        candidates = processes.collect_safe_processes(min_memory_mb=100.0)
        dns = [task for task in cleaner.get_tasks() if task.id == "dns"]
        detail = (
            f"{len(candidates)} application(s) > 100 Mo fermée(s), "
            "cache DNS vidé."
        )
        if not messagebox.askyesno(
            "Mode performance",
            f"{detail}\n\nSystème, sécurité et applis protégées exclus.\nContinuer ?",
        ):
            return
        results = processes.terminate_many(candidates)
        for task in dns:
            cleaner.clean_task(task)
        self._refresh_processes()
        if self._alive(getattr(self, "freed_chart", None)):
            self.freed_chart.refresh()
        self._report("NETTOYAGE RAPIDE", results)

    def _export_report(self) -> None:
        """Écrit un rapport texte complet sur le Bureau."""
        data = self.monitor_service.snapshot()
        snapshot = self.storage_scanner.snapshot()
        lines = [
            "==========================================================",
            "  RAPPORT SYSTÈME — The Golden Clean",
            f"  Généré le {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "==========================================================",
            "",
            f"Processeur      : {data['cpu']:.0f} %",
            f"Mémoire         : {data['ram']:.0f} % "
            f"({utils.format_size(data['ram_used'])} / {utils.format_size(data['ram_total'])})",
            f"GPU             : {data['gpu_name']} — "
            f"{('%.0f %%' % data['gpu_usage']) if data['gpu_usage'] is not None else '—'}",
            f"Réseau Wi-Fi    : {data['net_ssid']} "
            f"↓ {utils.format_size(data['net_down'])}/s ↑ {utils.format_size(data['net_up'])}/s",
            f"Disque C:       : {data['disk']:.0f} % "
            f"({utils.format_size(data['disk_free'])} libres)",
            f"E/S disque      : ↓ {utils.format_size(data['disk_read'])}/s "
            f"↑ {utils.format_size(data['disk_write'])}/s",
            f"Processus       : {data['process_count']}",
            f"Uptime          : {data['uptime']}",
            "",
            "---- Top 10 consommateurs (RAM) ----",
        ]
        for item in data["top"][:10]:
            lines.append(
                f"  {item['name'][:34]:34}  "
                f"{item['memory'] / (1024 * 1024):8.1f} Mo  {item['cpu']:5.1f} % CPU"
            )
        lines += [
            "",
            "---- Stockage ----",
        ]
        for drive in snapshot.drives:
            lines.append(
                f"  {drive['device']}  {drive['percent']:.0f} %  "
                f"{utils.format_size(drive['free'])} libres"
            )
        lines += [
            "",
            f"Dernier scan : {snapshot.scanned_files} fichiers, "
            f"{utils.format_size(snapshot.scanned_bytes)} analysés",
            "",
            "Sécurité Windows : INTACTE",
            "Signé Youssef — The Golden Clean",
        ]
        target = Path.home() / "Desktop" / "The Golden Clean - Rapport.txt"
        try:
            target.write_text("\n".join(lines), encoding="utf-8")
            messagebox.showinfo("Rapport", f"Rapport enregistré :\n{target}")
        except Exception as exc:
            messagebox.showerror("Rapport", f"Échec : {exc}")

    def _toggle_auto_clean(self) -> None:
        self.preferences["auto_clean"] = bool(self.auto_clean_var.get())
        settings.save(self.preferences, source="interface")
        log(f"Auto-nettoyage au démarrage : {'activé' if self.auto_clean_var.get() else 'désactivé'}")

    def _quick_full_clean(self) -> None:
        tasks = [task for task in cleaner.get_tasks() if not task.caution]
        if self.emergency_active:
            messagebox.showinfo(
                "Arrêt d'urgence", "Réactive les actions avant de lancer un nettoyage.",
                parent=self,
            )
            return
        if self.cleaning_running:
            messagebox.showinfo("Occupé", "Un nettoyage est déjà en cours.")
            return
        self.show_view("cleaning")
        if messagebox.askyesno(
            "Nettoyage intégral",
            f"{len(tasks)} tâches de cache sûres vont être exécutées.\n\n"
            "Système, sécurité et fichiers protégés exclus.\nContinuer ?",
        ):
            for task in cleaner.get_tasks():
                self.cleaning_vars[task.id].set(not task.caution)
            self._start_cleaning(tasks)

    def _estimate_sizes(self) -> None:
        if self.emergency_active:
            return
        self.clean_status.configure(text="ESTIMATION…")
        self.update_idletasks()
        generation = self.emergency_generation

        def worker() -> None:
            sizes = {task.id: cleaner.estimate_size(task) for task in cleaner.get_tasks()}
            try:
                self.after(
                    0,
                    lambda: (
                        self._apply_estimates(sizes)
                        if generation == self.emergency_generation else None
                    ),
                )
            except Exception:
                pass  # fenêtre fermée pendant l'estimation : aucun thread orphelin

        threading.Thread(target=worker, daemon=True).start()

    def _apply_estimates(self, sizes: dict[str, int]) -> None:
        for task_id, size in sizes.items():
            label = self.task_size_labels.get(task_id)
            if label is not None:
                label.configure(text=f"{task_id}  ·  {utils.format_size(size)}")
        self.clean_status.configure(text="ESTIMATION TERMINÉE.")
        self._sound(sound.SOUND_SCAN)

    def _clean_selected(self) -> None:
        if self.emergency_active:
            messagebox.showinfo(
                "Arrêt d'urgence", "Réactive les actions avant de lancer un nettoyage.",
                parent=self,
            )
            return
        if self.cleaning_running:
            messagebox.showinfo("Occupé", "Nettoyage déjà en cours.")
            return
        selected = [task for task in cleaner.get_tasks() if self.cleaning_vars[task.id].get()]
        if not selected:
            messagebox.showinfo(tr("Sélection"), "Coche au moins une tâche.", parent=self)
            return
        if messagebox.askyesno(
            "Confirmer", f"{len(selected)} tâche(s). Caches uniquement, sécurité intacte."
        ):
            self._start_cleaning(selected)

    def _start_cleaning(self, tasks: list[cleaner.CleaningTask]) -> None:
        self.cleaning_running = True
        self.emergency_stop_event.clear()
        self.clean_progress.set(0)
        self.result_box.configure(state="normal")
        self.result_box.delete("1.0", "end")
        self.result_box.configure(state="disabled")

        def worker() -> None:
            def progress(index, total, text, fraction):
                self.clean_queue.put(("progress", index, total, text, fraction))

            results = cleaner.clean_tasks(
                tasks, progress_callback=progress, stop_event=self.emergency_stop_event
            )
            cancelled = any(item.cancelled for item in results)
            self.clean_queue.put(
                ("cancelled" if cancelled else "done", results,
                 sum(item.freed_bytes for item in results),
                 sum(item.deleted_count for item in results),
                 sum(item.skipped_count for item in results))
            )

        threading.Thread(target=worker, daemon=True, name="TGC-Cleaning").start()
        self._set_cleaning_enabled(False)
        self.after(100, self._poll_cleaning)

    def _poll_cleaning(self) -> None:
        try:
            while True:
                message = self.clean_queue.get_nowait()
                if message[0] == "progress":
                    _, index, total, text, fraction = message
                    self.clean_status.configure(text=f"{text.upper()}  {index}/{total}")
                    self.clean_progress.set(fraction)
                elif message[0] in ("done", "cancelled"):
                    _, results, freed, deleted, skipped = message
                    self.cleaning_running = False
                    self._show_clean_results(
                        results, freed, deleted, skipped,
                        cancelled=(message[0] == "cancelled"),
                    )
                    self._set_cleaning_enabled(not self.emergency_active)
                    return
        except queue.Empty:
            pass
        self.after(100, self._poll_cleaning)

    def _show_clean_results(self, results, freed, deleted, skipped, cancelled: bool = False) -> None:
        self.clean_progress.set(1.0)
        self.clean_status.configure(text="TERMINÉ.")
        lines = [
            "================================================",
            "  The Golden Clean  ·  RAPPORT DE NETTOYAGE",
            "================================================",
            "",
        ]
        for item in results:
            lines.append(f"• {item.task_name}  →  {utils.format_size(item.freed_bytes)}")
            for error in item.errors:
                lines.append(f"    ! {error}")
            if getattr(item, "cancelled", False):
                lines.append("    ! ARRÊT D'URGENCE : tâche interrompue entre deux éléments.")
            note = str(getattr(item, "irreversible_note", "") or "")
            if note:
                lines.append(f"    ! {note}")
        lines += [
            "",
            "------------------------------------------------",
            f"LIBÉRÉ       : {utils.format_size(freed)}",
            f"SUPPRIMÉS    : {deleted}",
            f"IGNORÉS      : {skipped} (verrouillés)",
        ]
        if cancelled:
            total_deleted = sum(int(getattr(item, "deleted_count", 0)) for item in results)
            lines += [
                "",
                "ARRÊT D'URGENCE : opération interrompue après un élément entier, "
                "jamais en pleine suppression.",
                (
                    f"{total_deleted} élément(s) déjà supprimé(s) sont irréversibles : "
                    "l'application ne peut pas les restaurer."
                    if total_deleted else
                    "Aucun élément n'avait encore été supprimé au moment de l'arrêt."
                ),
            ]
        lines += ["", "SÉCURITÉ WINDOWS : INTACTE"]
        self.result_box.configure(state="normal")
        self.result_box.delete("1.0", "end")
        self.result_box.insert("1.0", "\n".join(lines))
        self.result_box.configure(state="disabled")
        log(
            f"Nettoyage {'interrompu par arrêt d’urgence' if cancelled else 'terminé'} : "
            f"{utils.format_size(freed)} libérés, {deleted} supprimés"
        )
        if self._alive(getattr(self, "freed_chart", None)):
            self.freed_chart.refresh()
        if self._alive(getattr(self, "stats_chart", None)):
            self._refresh_statistics()
        if self.guide_waiting_result:
            self._guide_show_results(results, freed, deleted, skipped)
        self._sound(sound.SOUND_CLEAN)
        self._flush_pending_rebuild()

    # ==================================================================
    # Assistant guidé (parcours sûr, jamais tout cocher automatiquement)
    # ==================================================================
    def _open_guided_assistant(self) -> None:
        if self.cleaning_running or self.duplicate_scanning:
            messagebox.showinfo(
                "Occupé", "Termine l'opération en cours avant d'ouvrir l'assistant."
            )
            return
        if self.assistant_window is not None and self.assistant_window.winfo_exists():
            self.assistant_window.lift()
            return
        window = ctk.CTkToplevel(self)
        window.title("Assistant guidé — nettoyage sûr")
        window.geometry("760x640")
        window.minsize(620, 520)
        window.transient(self)
        window.configure(fg_color=COLORS["bg"])
        window.protocol("WM_DELETE_WINDOW", self._close_guided_assistant)
        self.assistant_window = window

        head = ctk.CTkFrame(window, fg_color="transparent")
        head.pack(fill="x", padx=22, pady=(18, 6))
        ctk.CTkLabel(
            head, text="ASSISTANT GUIDÉ", font=FONT_H2, text_color=COLORS["text"]
        ).pack(side="left")
        self.guide_step_label = ctk.CTkLabel(
            head, text="", font=FONT_SMALL, text_color=COLORS["accent"]
        )
        self.guide_step_label.pack(side="right")

        self.guide_body = ctk.CTkScrollableFrame(
            window, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        self.guide_body.pack(fill="both", expand=True, padx=22, pady=6)
        self.guide_nav = ctk.CTkFrame(window, fg_color="transparent")
        self.guide_nav.pack(fill="x", padx=22, pady=(6, 18))

        self.guide_step = 0
        self.guide_vars = {}
        self.guide_sizes = {}
        self.guide_results = None
        self.guide_waiting_result = False
        self._guide_render()

    def _close_guided_assistant(self) -> None:
        window = self.assistant_window
        self.assistant_window = None
        self.guide_waiting_result = False
        if window is not None:
            try:
                window.destroy()
            except Exception:
                pass

    @staticmethod
    def _safe_default_tasks() -> list:
        """Caches/temporaires autorisés uniquement (jamais les tâches 'attention')."""
        return [
            task for task in cleaner.get_tasks()
            if task.enabled_by_default and not task.caution
        ]

    def _guide_nav_button(self, text: str, command, primary: bool = False) -> None:
        ctk.CTkButton(
            self.guide_nav, text=text, height=34, font=FONT_SMALL,
            fg_color=COLORS["accent"] if primary else COLORS["panel_light"],
            hover_color=tint(COLORS["accent"], 0.75) if primary else COLORS["border"],
            text_color=COLORS["bg"] if primary else COLORS["text"],
            command=command,
        ).pack(side="left", padx=(0, 8))

    def _guide_clear(self) -> None:
        for widget in list(self.guide_body.winfo_children()):
            widget.destroy()
        for widget in list(self.guide_nav.winfo_children()):
            widget.destroy()

    def _guide_text(self, text: str, primary: bool = False) -> None:
        ctk.CTkLabel(
            self.guide_body, text=text, font=FONT_BODY if primary else FONT_SMALL,
            text_color=COLORS["text"] if primary else COLORS["text_muted"],
            justify="left", anchor="w", wraplength=680,
        ).pack(fill="x", padx=18, pady=(12 if primary else 2, 6))

    def _guide_render(self) -> None:
        """Affiche l'étape courante du parcours."""
        window = self.assistant_window
        if window is None or not window.winfo_exists():
            return
        previous = {
            key: variable.get()
            for key, variable in getattr(self, "guide_vars", {}).items()
        }
        self._guide_clear()
        step = self.guide_step
        titles = (
            "1/6  INTRODUCTION", "2/6  ANALYSE", "3/6  SÉLECTION EXPLICITE",
            "4/6  RÉSUMÉ EXACT", "5/6  CONFIRMATION", "6/6  RÉSULTAT",
        )
        self.guide_step_label.configure(text=titles[step] if step < len(titles) else "")

        if step == 0:
            self._guide_text(
                "Ce parcours nettoie uniquement des caches et fichiers temporaires connus.",
                primary=True,
            )
            self._guide_text(
                "Whitelist stricte, aucun fichier Windows / Defender / antivirus / pare-feu, "
                "fichiers verrouillés ignorés, journal complet. Les doublons et fichiers "
                "choisis vont à la Corbeille ; les caches régénérables sont vidés.\n\n"
                "Rien n'est coché automatiquement sur toutes les tâches : seuls les "
                "temporaires et caches sûrs sont proposés par défaut.",
            )
            self._guide_nav_button("ANNULER", self._close_guided_assistant)
            self._guide_nav_button(
                "COMMENCER L'ANALYSE", lambda: self._guide_start_analysis(), primary=True
            )
        elif step == 1:
            self._guide_text(
                "Analyse en cours (lecture seule). Aucune suppression n'est effectuée.",
                primary=True,
            )
            self.guide_status = ctk.CTkLabel(
                self.guide_body, text="Estimation des éléments sûrs…",
                font=FONT_SMALL, text_color=COLORS["accent"], anchor="w",
            )
            self.guide_status.pack(fill="x", padx=18, pady=10)
            self._guide_nav_button("RETOUR", lambda: self._guide_go(0))
        elif step == 2:
            self._guide_text(
                "Choisis explicitement les tâches à exécuter.", primary=True
            )
            self._guide_text(
                "Cochées par défaut : temporaires et caches sûrs uniquement. "
                "Les éléments « OPTIONNEL » ne sont jamais cochés automatiquement.",
            )
            for task in cleaner.get_tasks():
                row = ctk.CTkFrame(
                    self.guide_body, fg_color=COLORS["panel_light"], corner_radius=10
                )
                row.pack(fill="x", padx=12, pady=3)
                variable = ctk.BooleanVar(
                    value=previous.get(
                        task.id, task.enabled_by_default and not task.caution
                    )
                )
                self.guide_vars[task.id] = variable
                ctk.CTkCheckBox(
                    row, text="", variable=variable, width=22,
                    checkbox_width=16, checkbox_height=16,
                    fg_color=COLORS["accent"],
                ).pack(side="left", padx=(8, 2), pady=8)
                ctk.CTkLabel(
                    row, text=task.name, font=FONT_SMALL,
                    text_color=COLORS["text"], anchor="w",
                ).pack(side="left", padx=4)
                badge = "OPTIONNEL" if task.caution else "SÛR"
                size = self.guide_sizes.get(task.id)
                detail = f"{badge}" + (f"  ·  ~{utils.format_size(size)}" if size else "")
                ctk.CTkLabel(
                    row, text=detail, font=FONT_SMALL,
                    text_color=COLORS["orange"] if task.caution else COLORS["green"],
                ).pack(side="right", padx=10)
            self._guide_nav_button("RIEN", self._guide_none)
            self._guide_nav_button("SÛRS PAR DÉFAUT", self._guide_defaults)
            self._guide_nav_button("RÉSUMÉ", lambda: self._guide_go(3), primary=True)
        elif step == 3:
            selected = self._guide_selected_tasks()
            self._guide_text("Résumé exact de la sélection.", primary=True)
            if not selected:
                self._guide_text("Aucune tâche sélectionnée. Reviens en arrière pour en choisir.")
            else:
                estimate = sum(self.guide_sizes.get(task.id, 0) for task in selected)
                self._guide_text(
                    f"{len(selected)} tâche(s) sélectionnée(s) :\n"
                    + "\n".join(f"• {task.name}" for task in selected)
                )
                self._guide_text(
                    f"Estimation (lecture seule) : {utils.format_size(estimate)}. "
                    "Le montant réellement libéré sera affiché après le nettoyage."
                )
            self._guide_nav_button("SÉLECTION", lambda: self._guide_go(2))
            self._guide_nav_button(
                "CONFIRMER", lambda: self._guide_go(4), primary=bool(selected)
            )
        elif step == 4:
            selected = self._guide_selected_tasks()
            self._guide_text("Dernière vérification avant nettoyage.", primary=True)
            self._guide_text(
                f"{len(selected)} tâche(s), caches et temporaires uniquement.\n"
                "Aucun fichier système, aucune modification de Defender / antivirus / "
                "pare-feu. Le journal reste actif.\n"
                "Confirmer lance le nettoyage réel."
            )
            self._guide_nav_button("RÉSUMÉ", lambda: self._guide_go(3))
            self._guide_nav_button(
                "NETTOYER", self._guide_confirm_clean, primary=True
            )
        else:
            results = self.guide_results
            self._guide_text("Résultat du nettoyage guidé.", primary=True)
            if results is None:
                self._guide_text("Nettoyage en cours… le rapport apparaîtra ici.")
            else:
                payload, freed, deleted, skipped = results
                lines = [f"• {item.task_name} → {utils.format_size(item.freed_bytes)}"
                         for item in payload]
                self._guide_text("\n".join(lines) or "Aucune tâche exécutée.")
                self._guide_text(
                    f"LIBÉRÉ : {utils.format_size(freed)}  ·  SUPPRIMÉS : {deleted}  ·  "
                    f"IGNORÉS (verrouillés) : {skipped}\nSÉCURITÉ WINDOWS : INTACTE"
                )
            self._guide_nav_button("TERMINER", self._close_guided_assistant, primary=True)

    def _guide_go(self, step: int) -> None:
        self.guide_step = step
        self._guide_render()

    def _guide_start_analysis(self) -> None:
        if self.cleaning_running or self.duplicate_scanning:
            messagebox.showinfo("Occupé", "Opération en cours, analyse différée.")
            return
        self._guide_go(1)

        def worker() -> None:
            tasks = self._safe_default_tasks()
            sizes = {task.id: cleaner.estimate_size(task) for task in tasks}
            self.after(0, lambda: self._guide_finish_analysis(sizes))

        threading.Thread(target=worker, daemon=True, name="tgc-guide").start()

    def _guide_finish_analysis(self, sizes: dict) -> None:
        if self.assistant_window is None or not self.assistant_window.winfo_exists():
            return
        self.guide_sizes = dict(sizes)
        self.guide_vars = {}
        self._guide_go(2)

    def _guide_defaults(self) -> None:
        selected = {task.id for task in self._safe_default_tasks()}
        for task_id, variable in self.guide_vars.items():
            variable.set(task_id in selected)

    def _guide_none(self) -> None:
        for variable in self.guide_vars.values():
            variable.set(False)

    def _guide_selected_tasks(self) -> list:
        return [
            task for task in cleaner.get_tasks()
            if self.guide_vars.get(task.id) is not None
            and self.guide_vars[task.id].get()
        ]

    def _guide_confirm_clean(self) -> None:
        if self.cleaning_running:
            messagebox.showinfo("Occupé", "Un nettoyage est déjà en cours.")
            return
        selected = self._guide_selected_tasks()
        if not selected:
            messagebox.showinfo(tr("Sélection"), "Coche au moins une tâche.", parent=self)
            return
        names = "\n".join(f"• {task.name}" for task in selected)
        if not messagebox.askyesno(
            "Confirmation",
            f"{len(selected)} tâche(s) vont être nettoyées :\n{names}\n\n"
            "Caches et temporaires de la whitelist uniquement.\nContinuer ?",
        ):
            return
        self.show_view("cleaning")
        for task in cleaner.get_tasks():
            self.cleaning_vars[task.id].set(task.id in {item.id for item in selected})
        self.guide_results = None
        self.guide_waiting_result = True
        self._guide_go(5)
        self._start_cleaning(selected)

    def _guide_show_results(self, results, freed, deleted, skipped) -> None:
        self.guide_waiting_result = False
        self.guide_results = (results, freed, deleted, skipped)
        self._guide_go(5)

    # ==================================================================
    # Démarrage
    # ==================================================================
    def _build_startup(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            parent,
            text="DÉSACTIVATION RÉVERSIBLE  ·  entrées de sécurité verrouillées",
            font=FONT_SMALL, text_color=COLORS["text_muted"], anchor="w",
        ).grid(row=0, column=0, sticky="ew", pady=(0, 10))
        tabs = ctk.CTkTabview(
            parent, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        tabs.grid(row=1, column=0, sticky="nsew")
        for name, key in (("ACTIFS", "active"), ("DÉSACTIVÉS", "disabled")):
            tab = tabs.add(name)
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)
            columns = [
                {"key": "name", "label": "PROGRAMME"},
                {"key": "location", "label": "EMPLACEMENT", "width": 160},
                {"key": "state", "label": "ÉTAT", "width": 120},
                {"key": "command", "label": "COMMANDE"},
            ]
            lists = ModernList(
                tab, columns=columns, row_height=36, height=330,
                on_select=lambda row, k=key: setattr(
                    self, f"selected_{k}", row.get("_entry")
                ),
            )
            lists.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
            setattr(self, f"startup_list_{key}", lists)
            toolbar = ctk.CTkFrame(tab, fg_color="transparent")
            toolbar.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))
            if key == "active":
                ctk.CTkButton(
                    toolbar, text="DÉSACTIVER", height=30, font=FONT_SMALL,
                    fg_color=tint(COLORS["danger"], 0.2), text_color=COLORS["danger"],
                    command=self._disable_startup,
                ).pack(side="left", padx=(0, 6))
            else:
                ctk.CTkButton(
                    toolbar, text="RESTAURER", height=30, font=FONT_SMALL,
                    fg_color=tint(COLORS["green"], 0.2), text_color=COLORS["green"],
                    command=self._restore_startup,
                ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(
                toolbar, text="ACTUALISER", height=30, font=FONT_SMALL,
                fg_color=COLORS["panel_light"], command=self._refresh_startup,
            ).pack(side="left")

    def _refresh_startup(self) -> None:
        try:
            self.startup_entries = startup.list_entries()
            self.disabled_entries = startup.list_disabled()

            def rows(entries, active: bool) -> list[dict]:
                return [
                    {
                        "name": entry.name,
                        "location": entry.location,
                        "state": "ACTIF" if active else "INACTIF",
                        "command": entry.command[:90],
                        "_entry": entry,
                        "color": COLORS["green"] if active else COLORS["text_muted"],
                    }
                    for entry in entries
                ]

            self.startup_list_active.set_rows(rows(self.startup_entries, True))
            self.startup_list_disabled.set_rows(rows(self.disabled_entries, False))
        except Exception as exc:
            log(f"Démarrage : {exc}", "WARNING")

    def _disable_startup(self) -> None:
        entry = self.selected_startup
        if not entry:
            messagebox.showinfo("Sélection", "Sélectionne une entrée active.")
            return
        if entry.protected:
            messagebox.showwarning("Protégée", "Entrée de sécurité — refusé.")
            return
        if not messagebox.askyesno(
            "Désactiver", f"Mettre « {entry.name} » en attente ?\nRestauration possible."
        ):
            return
        ok, message = startup.disable(entry)
        self._refresh_startup()
        messagebox.showinfo("Résultat", ("OK — " if ok else "Échec — ") + message)

    def _restore_startup(self) -> None:
        entry = self.selected_disabled
        if not entry:
            messagebox.showinfo("Sélection", "Sélectionne une entrée désactivée.")
            return
        ok, message = startup.restore(entry)
        self._refresh_startup()
        messagebox.showinfo("Résultat", ("OK — " if ok else "Échec — ") + message)

    # ==================================================================
    # Journal / À propos
    # ==================================================================
    # ==================================================================
    # Stockage
    # ==================================================================
    def _build_storage(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(4, weight=1)

        drives = ctk.CTkFrame(
            parent, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        drives.grid(row=0, column=0, sticky="ew")
        drives.grid_columnconfigure((0, 1, 2, 3), weight=1)
        self.drive_cards: list[dict] = []
        for index in range(4):
            card = ctk.CTkFrame(drives, fg_color=COLORS["panel_light"], corner_radius=10)
            card.grid(row=0, column=index, sticky="nsew", padx=8, pady=10)
            name = ctk.CTkLabel(
                card, text="—", font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="w",
            )
            name.pack(fill="x", padx=10, pady=(8, 2))
            detail = ctk.CTkLabel(
                card, text="—", font=FONT_CAPS,
                text_color=COLORS["text"], anchor="w",
            )
            detail.pack(fill="x", padx=10)
            bar = ctk.CTkProgressBar(
                card, height=7, progress_color=COLORS["accent"],
                fg_color=COLORS["border"],
            )
            bar.set(0)
            bar.pack(fill="x", padx=10, pady=(6, 10))
            self.drive_cards.append({"name": name, "detail": detail, "bar": bar})

        toolbar = ctk.CTkFrame(parent, fg_color="transparent")
        toolbar.grid(row=1, column=0, sticky="ew", pady=(12, 6))
        for text, color, command in (
            (tr("SCANNER MON PROFIL"), COLORS["accent"], self._scan_user_profile),
            (tr("CHOISIR UN DOSSIER"), COLORS["green"], self._choose_scan_folder),
            (tr("ARRÊTER"), COLORS["danger"], self.storage_scanner.cancel),
        ):
            ctk.CTkButton(
                toolbar, text=text, height=32, font=FONT_SMALL, anchor=rtl_anchor(),
                fg_color=tint(color, 0.16), text_color=color,
                border_width=1, border_color=tint(color, 0.4), command=command,
            ).pack(side="left", padx=(0, 8))
        for text, command in (
            (tr("OUVRIR"), self._open_selected_file),
            (tr("→ CORBEILLE"), self._recycle_selected_file),
        ):
            ctk.CTkButton(
                toolbar, text=text, height=32, font=FONT_SMALL, anchor=rtl_anchor(),
                fg_color=COLORS["panel_light"], command=command,
            ).pack(side="right", padx=(6, 0))

        self.storage_status = ctk.CTkLabel(
            parent, text="Prêt. Sélectionne un dossier à analyser.",
            font=FONT_SMALL, text_color=COLORS["text_muted"], anchor="w",
        )
        self.storage_status.grid(row=2, column=0, sticky="ew", pady=(0, 8))

        # 5.3.0 — USB : détection DRIVE_REMOVABLE uniquement, scan en lecture
        # seule, whitelist utilisateur, corbeille après confirmation explicite.
        usb = ctk.CTkFrame(
            parent, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        usb.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        usb.grid_columnconfigure((0, 1, 2), weight=1)
        ctk.CTkLabel(
            usb, text=tr("LECTEURS AMOVIBLES (USB)"), font=FONT_H3,
            text_color=COLORS["text"], anchor=rtl_anchor(),
        ).grid(row=0, column=0, columnspan=3, sticky="ew", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            usb,
            text=" Lecture seule · jamais les disques fixes, System32 ni les outils de sécurité.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=1, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 6))
        self.usb_ext_var = ctk.StringVar(
            value=",".join(self.usb_whitelist["extensions"])
        )
        ctk.CTkEntry(
            usb, textvariable=self.usb_ext_var, height=30, font=FONT_SMALL,
            placeholder_text="WHITELIST : .tmp,.log,.old",
            fg_color=COLORS["bg"], border_color=COLORS["border"],
            text_color=COLORS["text"], corner_radius=9,
        ).grid(row=2, column=0, sticky="ew", padx=(14, 6), pady=(0, 6))
        ctk.CTkButton(
            usb, text="ENREGISTRER WHITELIST", height=30, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._apply_usb_whitelist,
        ).grid(row=2, column=1, sticky="ew", padx=6, pady=(0, 6))
        self.usb_drive_var = ctk.StringVar(value="")
        self.usb_drive_combo = ctk.CTkComboBox(
            usb, variable=self.usb_drive_var, values=[], height=30,
            font=FONT_SMALL, state="readonly",
            fg_color=COLORS["bg"], border_color=COLORS["border"],
            text_color=COLORS["text"],
        )
        self.usb_drive_combo.grid(row=2, column=2, sticky="ew", padx=(6, 14), pady=(0, 6))
        for column, (label, color, command, tooltip) in enumerate(
            (
                (tr("DÉTECTER USB"), COLORS["accent"], self._detect_usb,
                 tr("Jamais les disques fixes, System32 ni les outils de sécurité.")),
                (tr("SCANNER USB (LECTURE SEULE)"), COLORS["green"], self._start_usb_scan,
                 tr("Analyse en lecture seule : aucun fichier n'est modifié.")),
                ("ARRÊTER LE SCAN USB", COLORS["danger"], self._cancel_usb_scan, ""),
            )
        ):
            button = ctk.CTkButton(
                usb, text=label, height=30, font=FONT_SMALL, anchor=rtl_anchor(),
                fg_color=tint(color, 0.16), text_color=color,
                border_width=1, border_color=tint(color, 0.4), command=command,
            )
            button.grid(row=3, column=column, sticky="ew", padx=(14 if column == 0 else 6, 6), pady=(0, 6))
            if tooltip:
                attach_tooltip(button, tooltip)
        self.usb_recycle_button = ctk.CTkButton(
            usb, text="→ CORBEILLE (USB)", height=30, font=FONT_SMALL,
            anchor=rtl_anchor(), fg_color=tint(COLORS["danger"], 0.18),
            text_color=COLORS["danger"], border_width=1,
            border_color=tint(COLORS["danger"], 0.45),
            command=self._recycle_usb_selection,
        )
        self.usb_recycle_button.grid(row=4, column=0, sticky="ew", padx=(14, 6), pady=(0, 6))
        self.usb_recycle_all_button = ctk.CTkButton(
            usb, text="→ CORBEILLE (TOUS)", height=30, font=FONT_SMALL,
            anchor=rtl_anchor(), fg_color=COLORS["panel_light"],
            border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], command=self._recycle_usb_all,
        )
        self.usb_recycle_all_button.grid(row=4, column=1, sticky="ew", padx=6, pady=(0, 6))
        self.usb_status = ctk.CTkLabel(
            usb, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(),
        )
        self.usb_status.grid(row=5, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 4))
        self.usb_list = ModernList(
            usb,
            columns=[
                {"key": "name", "label": "FICHIER", "font": FONT_SMALL},
                {"key": "size", "label": "TAILLE", "width": 100, "font": FONT_SMALL},
                {"key": "modified", "label": "MODIFIÉ", "width": 100, "font": FONT_SMALL},
            ],
            row_height=26, height=130,
            on_select=lambda row: setattr(self, "selected_usb_file", row.get("_path")),
        )
        self.usb_list.grid(row=6, column=0, columnspan=3, sticky="ew", padx=8, pady=(0, 10))

        lists = ctk.CTkFrame(parent, fg_color="transparent")
        lists.grid(row=4, column=0, sticky="nsew")
        lists.grid_columnconfigure((0, 1), weight=1)
        lists.grid_rowconfigure(0, weight=1)

        files_frame = ctk.CTkFrame(
            lists, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        files_frame.grid(row=0, column=0, sticky="nsew")
        files_frame.grid_columnconfigure(0, weight=1)
        files_frame.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            files_frame, text="GROS FICHIERS (≥ 25 Mo)", font=FONT_H3,
            text_color=COLORS["text"], anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 4))
        self.file_list = ModernList(
            files_frame,
            columns=[
                {"key": "name", "label": "FICHIER"},
                {"key": "size", "label": "TAILLE", "width": 100},
                {"key": "modified", "label": "MODIFIÉ", "width": 105},
            ],
            row_height=34, height=300,
            on_select=lambda row: setattr(self, "selected_file", row.get("_path")),
        )
        self.file_list.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 8))

        folders_frame = ctk.CTkFrame(
            lists, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        folders_frame.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        folders_frame.grid_columnconfigure(0, weight=1)
        folders_frame.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            folders_frame, text="DOSSIERS LES PLUS LOURDS", font=FONT_H3,
            text_color=COLORS["text"], anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 4))
        self.folder_list = ModernList(
            folders_frame,
            columns=[
                {"key": "name", "label": "DOSSIER"},
                {"key": "size", "label": "TAILLE", "width": 100},
                {"key": "files", "label": "FICHIERS", "width": 80},
            ],
            row_height=34, height=300,
            on_select=lambda row: setattr(self, "selected_folder", row.get("_path")),
        )
        self.folder_list.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 8))

    def _refresh_storage_ui(self) -> None:
        if not hasattr(self, "drive_cards"):
            return
        snapshot = self.storage_scanner.snapshot()
        for index, drive in enumerate(snapshot.drives[:4]):
            card = self.drive_cards[index]
            card["name"].configure(text=f"{drive['device']}  {drive['fstype']}")
            card["detail"].configure(
                text=(
                    f"{drive['percent']:.0f}%  ·  "
                    f"{utils.format_size(drive['free'])} libres"
                )
            )
            card["bar"].set(max(0.0, min(1.0, drive["percent"] / 100)))
        for card in self.drive_cards[len(snapshot.drives) :]:
            card["name"].configure(text="—")
            card["detail"].configure(text="—")
            card["bar"].set(0)

        files = [
            {
                "name": item["name"],
                "size": utils.format_size(item["size"]),
                "modified": item["modified"],
                "_path": item["path"],
            }
            for item in snapshot.large_files[:120]
        ]
        folders = [
            {
                "name": item["name"],
                "size": utils.format_size(item["size"]),
                "files": str(item["files"]),
                "_path": str(__import__("pathlib").Path(snapshot.root) / item["name"]),
            }
            for item in snapshot.folders
        ]
        self.file_list.set_rows(files)
        self.folder_list.set_rows(folders)
        self.storage_status.configure(
            text=(
                f"{'SCAN EN COURS' if snapshot.scanning else 'SCAN TERMINÉ'}  ·  "
                f"{snapshot.scanned_files} fichiers  ·  "
                f"{utils.format_size(snapshot.scanned_bytes)} analysés  ·  "
                f"racine : {snapshot.root}"
            )
        )

    def _scan_user_profile(self) -> None:
        ok, message = self.storage_scanner.start_scan(str(__import__("pathlib").Path.home()))
        if not ok:
            messagebox.showinfo("Scan", message)

    def _choose_scan_folder(self) -> None:
        folder = filedialog.askdirectory(title="Dossier à analyser")
        if folder:
            ok, message = self.storage_scanner.start_scan(folder)
            if not ok:
                messagebox.showinfo("Scan", message)

    def _open_selected_file(self) -> None:
        path = self.selected_file or self.selected_folder
        if not path:
            messagebox.showinfo("Sélection", "Sélectionne un élément dans la liste.")
            return
        utils.open_in_explorer(path)

    def _recycle_selected_file(self) -> None:
        path = self.selected_file
        if not path:
            messagebox.showinfo(
                "Sélection", "Sélectionne un FICHIER (les dossiers ne sont pas supprimés ici)."
            )
            return
        if not messagebox.askyesno(
            "Corbeille", f"Envoyer à la corbeille ?\n\n{path}\n\nOpération réversible."
        ):
            return
        ok, message = storage.send_to_recycle_bin(path)
        messagebox.showinfo("Résultat", ("OK — " if ok else "Échec — ") + message)
        if ok:
            self.selected_file = None
            self._refresh_storage_ui()

    # ==================================================================
    # USB — lecture seule, whitelist, corbeille après confirmation
    # ==================================================================
    def _usb_extensions(self) -> list[str]:
        raw = self.usb_ext_var.get() if hasattr(self, "usb_ext_var") else ""
        return [part.strip().lower() for part in raw.split(",") if part.strip()]

    def _apply_usb_whitelist(self) -> None:
        requested = self._usb_extensions()
        saved = usb_scan.save_whitelist(requested, self.usb_whitelist.get("folders"))
        self.usb_whitelist = saved
        self.usb_ext_var.set(",".join(saved["extensions"]))
        dropped = len(requested) - len(saved["extensions"])
        note = f" · {dropped} entrée(s) invalide(s) ignorée(s)" if dropped > 0 else ""
        self.usb_status.configure(
            text=f"Whitelist USB enregistrée : {len(saved['extensions'])} extensions{note}."
        )
        log(f"Whitelist USB mise à jour : {saved['extensions']}")

    def _detect_usb(self) -> None:
        drives = usb_scan.removable_drives()
        self.usb_drives = drives
        mounts = [item["mount"] for item in drives]
        combo = getattr(self, "usb_drive_combo", None)
        if self._alive(combo):
            combo.configure(values=mounts)
            self.usb_drive_var.set(mounts[0] if mounts else "")
        if drives:
            detail = ", ".join(
                f"{item['mount']} ({utils.format_size(item['free'])} libres)"
                if item.get("available") else f"{item['mount']} (sans média)"
                for item in drives
            )
            self.usb_status.configure(text=f"{len(drives)} lecteur(s) amovible(s) : {detail}")
        else:
            self.usb_status.configure(text=tr("Aucun lecteur amovible détecté"))
        log(f"Détection USB : {len(drives)} lecteur(s) amovible(s).")
        self._record_permission(
            permission_log.EVENT_USB, "Énumération USB (lecture seule)",
            f"{len(drives)} lecteur(s) amovible(s)",
        )

    def _start_usb_scan(self) -> None:
        if not self._guard_visual_change():
            return
        mount = self.usb_drive_var.get().strip()
        if not mount:
            self._detect_usb()
            mount = self.usb_drive_var.get().strip()
        if not mount:
            messagebox.showinfo(
                "USB", tr("Aucun lecteur amovible détecté."), parent=self
            )
            return
        extensions = self._usb_extensions()
        self._record_permission(
            permission_log.EVENT_USB, "Accès USB demandé (lecture seule)",
            f"{mount} · {len(extensions)} extension(s)",
            permission_log.STATUS_REQUEST,
        )
        ok, message = self.usb_scanner.start_scan(
            mount, extensions=extensions,
            folders=self.usb_whitelist.get("folders"),
            require_removable=True,
        )
        self.usb_status.configure(text=message)
        if not ok:
            messagebox.showinfo("USB", message, parent=self)
        else:
            log(f"Scan USB démarré sur {mount} (lecture seule).")

    def _cancel_usb_scan(self) -> None:
        if not self.usb_scanner.busy():
            return
        self.usb_scanner.cancel()
        self.usb_status.configure(text="Scan USB annulé — lecture seule.")
        log("Scan USB annulé par l'utilisateur.")

    def _refresh_usb_ui(self) -> None:
        listing = getattr(self, "usb_list", None)
        if not self._alive(listing):
            return
        snapshot = self.usb_scanner.snapshot()
        listing.set_rows(
            [
                {
                    "name": item["name"],
                    "size": utils.format_size(item["size"]),
                    "modified": item["modified"],
                    "_path": item["path"],
                }
                for item in snapshot.candidates
            ]
        )
        count, total = snapshot.summary()
        if snapshot.scanning:
            text = (
                f"SCAN USB EN COURS · {snapshot.scanned_files} fichiers · "
                f"{utils.format_size(snapshot.scanned_bytes)} analysés"
            )
        elif count:
            text = (
                f"SCAN TERMINÉ · {count} fichier(s) · {utils.format_size(total)} "
                "— résumé exact, aucun fichier modifié"
            )
        elif snapshot.error:
            text = f"Erreur de scan USB : {snapshot.error}"
        elif snapshot.started_at:
            text = "Scan terminé sans candidat correspondant à la whitelist."
        else:
            text = "Prêt. Détecte un lecteur amovible puis lance un scan en lecture seule."
        self.usb_status.configure(text=text)
        enabled = "normal" if count and not snapshot.scanning else "disabled"
        for name in ("usb_recycle_button", "usb_recycle_all_button"):
            button = getattr(self, name, None)
            if self._alive(button):
                button.configure(state=enabled)

    def _recycle_usb_selection(self) -> None:
        path = self.selected_usb_file
        if not path:
            messagebox.showinfo(
                tr("Sélection"), tr("Sélectionne un élément dans la liste."), parent=self,
            )
            return
        snapshot = self.usb_scanner.snapshot()
        count, total = snapshot.summary()
        size = next(
            (item["size"] for item in snapshot.candidates if item["path"] == path), 0
        )
        if not utils.is_path_safe(path):
            log(f"USB corbeille refusée (chemin protégé) : {path}", "WARNING")
            messagebox.showerror("USB", "Chemin protégé — opération refusée.", parent=self)
            return
        question = (
            f"Résumé exact du scan : {count} fichier(s) · {utils.format_size(total)}.\n"
            f"Sélection : 1 fichier · {utils.format_size(size)}.\n\n{path}\n\n"
            f"{tr('Opération réversible.')}"
        )
        if not messagebox.askyesno(tr("Corbeille"), question, parent=self):
            return
        ok, message = storage.send_to_recycle_bin(path)
        log(f"USB → corbeille : {path} ({utils.format_size(size)}) — {message}")
        if ok:
            self.usb_scanner.drop([path])
            self.selected_usb_file = None
        messagebox.showinfo(tr("Résultat"), ("OK — " if ok else "Échec — ") + message, parent=self)
        self._refresh_usb_ui()

    def _recycle_usb_all(self) -> None:
        snapshot = self.usb_scanner.snapshot()
        paths = list(snapshot.candidates)
        count, total = snapshot.summary()
        if not paths:
            messagebox.showinfo(
                tr("Sélection"), tr("Sélectionne un élément dans la liste."), parent=self,
            )
            return
        question = (
            f"Résumé exact du scan : {count} fichier(s) · {utils.format_size(total)}.\n"
            f"Tous ces fichiers seront envoyés à la Corbeille Windows.\n\n"
            f"{tr('Opération réversible.')}"
        )
        if not messagebox.askyesno(tr("Corbeille"), question, parent=self):
            return
        sent: list[str] = []
        failures = 0
        for item in paths:
            path = item["path"]
            ok, message = storage.send_to_recycle_bin(path)
            if ok:
                sent.append(path)
                log(f"USB → corbeille : {path} ({utils.format_size(item['size'])})")
            else:
                failures += 1
                log(f"USB corbeille échec : {path} — {message}", "WARNING")
        self.usb_scanner.drop(sent)
        self.selected_usb_file = None
        messagebox.showinfo(
            tr("Résultat"),
            f"{len(sent)} fichier(s) envoyé(s) à la corbeille, {failures} échec(s).",
            parent=self,
        )
        self._refresh_usb_ui()

    # ==================================================================
    # Widgets bureau
    # ==================================================================
    def _build_widgets(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(3, weight=1)

        intro = ctk.CTkFrame(
            parent, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        intro.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            intro,
            text="CRÉE TES WIDGETS DE PERFORMANCE SUR LE BUREAU",
            font=FONT_H2, text_color=COLORS["text"], anchor="w",
        ).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            intro,
            text=(
                "Ils restent au-dessus des fenêtres, se déplacent par glisser-déposer "
                "et se reconnectent automatiquement au prochain démarrage."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"], anchor="w",
        ).pack(anchor="w", padx=18, pady=(0, 14))

        actions = ctk.CTkFrame(parent, fg_color="transparent")
        actions.grid(row=1, column=0, sticky="ew", pady=12)
        ctk.CTkButton(
            actions, text="CRÉER UN WIDGET PERSONNALISÉ", height=38, font=FONT_BODY,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], command=self._create_widget_dialog,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text="PRESET CPU + RAM", height=38, font=FONT_BODY,
            fg_color=tint(COLORS["green"], 0.16), text_color=COLORS["green"],
            border_width=1, border_color=tint(COLORS["green"], 0.4),
            command=lambda: self.widget_manager.create({"metrics": ["cpu", "ram"]}),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text="PRESET TOUT", height=38, font=FONT_BODY,
            fg_color=tint(COLORS["purple"], 0.16), text_color=COLORS["purple"],
            border_width=1, border_color=tint(COLORS["purple"], 0.4),
            command=lambda: self.widget_manager.create(
                {
                    "metrics": ["cpu", "ram", "gpu", "net", "disk"],
                    "style": "dashboard",
                    "size": "Grand",
                    "width": 290,
                }
            ),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text="PLEIN ÉCRAN", height=38, font=FONT_BODY,
            fg_color=tint(COLORS["pink"], 0.16), text_color=COLORS["pink"],
            border_width=1, border_color=tint(COLORS["pink"], 0.4),
            command=lambda: self.widget_manager.create(
                {
                    "metrics": ["cpu", "ram", "gpu", "net", "disk"],
                    "style": "dashboard",
                    "fullscreen": True,
                    "opacity": 0.78,
                }
            ),
        ).pack(side="left")

        self.widgets_scroll = ctk.CTkScrollableFrame(
            parent, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        self.widgets_scroll.grid(row=3, column=0, sticky="nsew")
        self.widgets_scroll.grid_columnconfigure(0, weight=1)

    def _refresh_widgets_ui(self) -> None:
        if not hasattr(self, "widgets_scroll"):
            return
        for child in list(self.widgets_scroll.winfo_children()):
            child.destroy()
        rows = self.widget_manager.settings
        if not rows:
            ctk.CTkLabel(
                self.widgets_scroll,
                text="Aucun widget pour le moment. Crée-en un ci-dessus.",
                font=FONT_SMALL, text_color=COLORS["text_muted"],
            ).pack(pady=30)
            return
        for settings in rows:
            row = ctk.CTkFrame(
                self.widgets_scroll, fg_color=COLORS["panel_light"], corner_radius=10
            )
            row.pack(fill="x", padx=8, pady=4)
            row.grid_columnconfigure(0, weight=1)
            metrics = ", ".join(
                desktop_widgets.METRICS[key]["label"]
                for key in settings.get("metrics", [])
                if key in desktop_widgets.METRICS
            )
            state = []
            if settings.get("locked"):
                state.append("VERROUILLÉ")
            if settings.get("hidden"):
                state.append("INVISIBLE")
            if settings.get("fullscreen"):
                state.append("PLEIN ÉCRAN")
            ctk.CTkLabel(
                row,
                text=f"{metrics or '—'}   ·   {settings.get('style', 'compact').upper()}"
                + (f"   ·   {' / '.join(state)}" if state else ""),
                font=FONT_BODY, text_color=COLORS["text"], anchor="w",
            ).grid(row=0, column=0, sticky="w", padx=14, pady=(8, 2))

            actions = ctk.CTkFrame(row, fg_color="transparent")
            actions.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))
            widget_id = settings.get("id")
            for text, action, color in (
                ("LOCK", "lock", COLORS["accent"]),
                ("HIDE", "hide", COLORS["green"]),
                ("STYLE", "style", COLORS["purple"]),
                ("TAILLE", "size", COLORS["orange"]),
                ("PLEIN ÉCRAN", "full", COLORS["pink"]),
                ("SUPPRIMER", "delete", COLORS["danger"]),
            ):
                ctk.CTkButton(
                    actions, text=text, height=24, font=FONT_SMALL,
                    fg_color=tint(color, 0.14), text_color=color,
                    command=lambda item=widget_id, act=action: self._widget_action(item, act),
                ).pack(side="left", padx=(0, 5))

    def _widget_action(self, widget_id: str | None, action: str) -> None:
        widget = self.widget_manager.widgets.get(widget_id)
        if widget is None:
            self._refresh_widgets_ui()
            return
        if action == "lock":
            widget.toggle_lock()
        elif action == "hide":
            widget.toggle_hidden()
        elif action == "style":
            widget.set_style(
                "dashboard" if widget.settings.get("style") == "compact" else "compact"
            )
        elif action == "size":
            sizes = list(desktop_widgets.SIZES)
            current = widget.settings.get("size", "Moyen")
            widget.set_size(sizes[(sizes.index(current) + 1) % len(sizes)])
        elif action == "full":
            widget.set_size("Moyen" if widget.settings.get("fullscreen") else "Plein écran")
        elif action == "delete":
            widget.close()
        self._refresh_widgets_ui()

    def _remove_widget(self, settings: dict) -> None:
        widget_id = settings.get("id")
        widget = self.widget_manager.widgets.get(widget_id)
        if widget:
            try:
                widget.destroy()
            except Exception:
                pass
        self.widget_manager.remove(widget_id, save=True)
        self._refresh_widgets_ui()

    def _create_widget_dialog(self) -> None:
        window = ctk.CTkToplevel(self)
        window.title("Nouveau widget — The Golden Clean")
        window.geometry("440x610")
        window.transient(self)
        window.grab_set()

        ctk.CTkLabel(
            window, text="CONFIGURER LE WIDGET", font=FONT_H2,
            text_color=COLORS["text"],
        ).pack(pady=(20, 4))
        ctk.CTkLabel(
            window, text="Choisis les métriques à afficher.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
        ).pack(pady=(0, 14))

        variables: dict[str, ctk.BooleanVar] = {}
        for key, spec in desktop_widgets.METRICS.items():
            variables[key] = ctk.BooleanVar(value=key in ("cpu", "ram"))
            ctk.CTkCheckBox(
                window, text=f"{spec['label']}", variable=variables[key],
                font=FONT_BODY, fg_color=spec["color"],
                checkbox_width=16, checkbox_height=16,
            ).pack(anchor="w", padx=40, pady=4)

        ctk.CTkLabel(
            window, text="INTERFACE", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        ).pack(fill="x", padx=40, pady=(14, 2))
        style_var = ctk.StringVar(value="compact")
        ctk.CTkOptionMenu(
            window, variable=style_var, values=["compact", "dashboard"]
        ).pack(fill="x", padx=40)

        ctk.CTkLabel(
            window, text="TAILLE", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        ).pack(fill="x", padx=40, pady=(10, 2))
        size_var = ctk.StringVar(value="Moyen")
        ctk.CTkOptionMenu(
            window, variable=size_var,
            values=list(desktop_widgets.SIZES) + ["Plein écran"],
        ).pack(fill="x", padx=40)

        ctk.CTkLabel(
            window, text="OPACITÉ", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        ).pack(fill="x", padx=40, pady=(14, 2))
        opacity = ctk.CTkSlider(window, from_=0.45, to=1.0, number_of_steps=11)
        opacity.set(0.92)
        opacity.pack(fill="x", padx=40)

        ctk.CTkLabel(
            window, text="LARGEUR", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        ).pack(fill="x", padx=40, pady=(12, 2))
        width = ctk.CTkSlider(window, from_=170, to=300, number_of_steps=13)
        width.set(210)
        width.pack(fill="x", padx=40)

        def create() -> None:
            selected = [key for key, variable in variables.items() if variable.get()]
            if not selected:
                messagebox.showinfo("Sélection", "Choisis au moins une métrique.", parent=window)
                return
            size_name = size_var.get()
            extra = (
                {"fullscreen": True}
                if size_name == "Plein écran"
                else {
                    "size": size_name,
                    "width": desktop_widgets.SIZES.get(size_name, desktop_widgets.SIZES["Moyen"])["width"],
                }
            )
            self.widget_manager.create(
                {
                    "metrics": selected,
                    "style": style_var.get(),
                    "opacity": round(float(opacity.get()), 2),
                    **extra,
                }
            )
            window.grab_release()
            window.destroy()
            self._refresh_widgets_ui()

        ctk.CTkButton(
            window, text="CRÉER LE WIDGET", height=40, font=FONT_BODY,
            fg_color=COLORS["accent"], text_color=COLORS["bg"], command=create,
        ).pack(fill="x", padx=40, pady=(22, 20))

    # ==================================================================
    # 5.9.0 — carte des modules, historique des suggestions, réparation
    # ==================================================================
    def _refresh_module_map(self) -> None:
        """Grille réelle des 34 tâches, avec recherche et filtre."""
        if getattr(self, "_rebuilding", False):
            return  # la trace du champ ne doit jamais recréer des cartes pendant un rebuild
        grid = getattr(self, "module_map_grid", None)
        if not self._alive(grid):
            return
        for child in list(grid.winfo_children()):
            child.destroy()
        checked = {
            task_id: bool(variable.get())
            for task_id, variable in self.cleaning_vars.items()
        }
        rows = module_map.build(checked)
        filtered = module_map.filter_rows(
            rows, self.module_map_query.get(), self.module_map_filter.get()
        )
        self.module_map_rows = filtered
        columns = max(1, int(config.MODULE_MAP_COLUMNS))
        for column in range(columns):
            grid.grid_columnconfigure(column, weight=1, minsize=180)
        for index, row in enumerate(filtered):
            card = ctk.CTkButton(
                grid,
                text=(
                    f"{row['icon']} {row['name']}\n"
                    f"{row['category']} · {'★' if row['favorite'] else '☆'} · "
                    f"{'COCHÉE' if row['checked'] else 'DÉCOCHÉE'} · "
                    f"{row['last_status']}"
                ),
                height=64, font=FONT_SMALL, corner_radius=10,
                anchor="w",
                fg_color=(
                    tint(row["label_color"], 0.16)
                    if row["label_color"] else COLORS["panel_light"]
                ),
                hover_color=COLORS["border"], text_color=COLORS["text"],
                border_width=1,
                border_color=row["label_color"] or COLORS["border"],
                command=lambda item=row: self._show_module_details(item),
            )
            card.grid(row=index // columns, column=index % columns, sticky="ew", padx=4, pady=4)
            attach_tooltip(card, module_map.detail_text(row))
        status = getattr(self, "module_map_status", None)
        if self._alive(status):
            status.configure(
                text=(
                    f"{len(filtered)} module(s) affiché(s) sur {len(rows)} tâche(s) réelles "
                    f"· recherche « {self.module_map_query.get()[:40]} » · "
                    f"filtre {self.module_map_filter.get()} — clique sur une carte pour les détails."
                )
            )

    def _show_module_details(self, row: dict) -> None:
        """Détails factuels d'une carte, jamais l'identifiant technique modifié."""
        dialog = ctk.CTkToplevel(self)
        dialog.title(f"Module — {row.get('id', '')}")
        dialog.geometry("640x480")
        dialog.transient(self)
        dialog.grab_set()
        box = ctk.CTkTextbox(
            dialog, font=FONT_SMALL, wrap="word", fg_color=COLORS["bg"],
            text_color=COLORS["text"], border_width=1, border_color=COLORS["border"],
        )
        box.pack(fill="both", expand=True, padx=16, pady=(16, 8))
        box.insert("1.0", module_map.detail_text(row))
        box.configure(state="disabled")
        ctk.CTkButton(
            dialog, text="FERMER", height=34, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=dialog.destroy,
        ).pack(pady=(0, 16))
        self.module_map_dialog = dialog

    def _refresh_suggestion_history_ui(self) -> None:
        box = getattr(self, "suggestion_history_box", None)
        if not self._alive(box):
            return
        entries = suggestion_history.load()
        lines = [
            f"{entry['timestamp']} — suggestion {suggestion_history.event_label(entry['event'])} "
            f": {entry['name']} ({entry['task_id']})"
            for entry in entries[-40:]
        ]
        if not lines:
            lines.append("Aucune décision enregistrée : accepte ou ignore explicitement une suggestion.")
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")

    def _export_suggestion_history(self, kind: str) -> None:
        if kind not in ("txt", "json", "csv"):
            return
        target = filedialog.asksaveasfilename(
            parent=self,
            title=f"Exporter l'historique des suggestions ({kind.upper()})",
            defaultextension=f".{kind}",
            initialfile=f"suggestions_the_golden_clean.{kind}",
            filetypes=((f"Fichiers {kind.upper()}", f"*.{kind}"), ("Tous les fichiers", "*.*")),
        )
        if not target:
            return
        try:
            path = suggestion_history.export(target, kind)
        except Exception as exc:
            messagebox.showerror("Export", f"Export impossible :\n{exc}", parent=self)
            return
        messagebox.showinfo(
            "Export", f"Historique exporté :\n{path}\n{len(suggestion_history.load())} entrée(s).",
            parent=self,
        )

    def _purge_suggestion_history(self) -> None:
        count = len(suggestion_history.load())
        if not messagebox.askyesno(
            "Purge de l'historique",
            f"{count} décision(s) seront supprimées de suggestion_history.json.\n\n"
            "L'historique de nettoyage (clean_history.json) n'est PAS touché.\n"
            "Confirmer la purge ?",
            parent=self,
        ):
            return
        removed = suggestion_history.purge()
        self._refresh_suggestion_history_ui()
        messagebox.showinfo("Purge", f"{removed} décision(s) supprimée(s).", parent=self)

    def _refresh_repair_ui(self) -> None:
        """Contrôle en lecture seule + sauvegardes locales datées disponibles."""
        box = getattr(self, "repair_status", None)
        if not self._alive(box):
            return
        self.repair_scan = settings_repair.scan()
        lines: list[str] = []
        for item in self.repair_scan:
            state = (
                "VALIDE" if item["valid"] and item["exists"]
                else "CORROMPU" if item["exists"] else "ABSENT"
            )
            lines.append(
                f"{item['key']} — {state}"
                + (f" ({item['issue']})" if item["issue"] else "")
                + f" · {len(item['backups'])} sauvegarde(s) datée(s)"
            )
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")
        keys = list(settings_repair.FILES)
        self.repair_file_combo.configure(values=keys)
        corrupt = [item["key"] for item in self.repair_scan if item["exists"] and not item["valid"]]
        chosen = self.repair_choice.get()
        if chosen not in keys:
            chosen = corrupt[0] if corrupt else keys[0]
        self.repair_choice.set(chosen)
        self._on_repair_file_change()

    def _on_repair_file_change(self) -> None:
        key = self.repair_choice.get()
        entry = next(
            (item for item in getattr(self, "repair_scan", []) if item["key"] == key), None
        )
        backups = (entry or {}).get("backups", [])
        labels = [
            f"{item['folder']} · {item['root']} · {item['bytes']} o"
            + ("" if item["valid"] else " · COPIE CORROMPUE")
            for item in backups
        ]
        if not labels:
            labels = ["(aucune sauvegarde)"]
        self.repair_backup_combo.configure(values=labels)
        self.repair_backup_choice.set(labels[0])
        self.repair_backup_data = backups
        button = getattr(self, "repair_restore_button", None)
        if self._alive(button):
            button.configure(state="normal" if backups else "disabled")

    def _restore_settings_backup(self) -> None:
        key = self.repair_choice.get()
        selection = self.repair_backup_choice.get()
        backups = getattr(self, "repair_backup_data", [])
        if key not in settings_repair.FILES or not backups or selection == "(aucune sauvegarde)":
            messagebox.showinfo("Réparation", "Aucune sauvegarde valide sélectionnée.", parent=self)
            return
        try:
            index = [
                f"{item['folder']} · {item['root']} · {item['bytes']} o"
                + ("" if item["valid"] else " · COPIE CORROMPUE")
                for item in backups
            ].index(selection)
        except ValueError:
            messagebox.showinfo("Réparation", "Sélection de sauvegarde introuvable.", parent=self)
            return
        candidate = backups[index]
        if not candidate["valid"]:
            messagebox.showerror("Réparation", "Cette copie est corrompue : restauration refusée.", parent=self)
            return
        if not messagebox.askyesno(
            "Restauration confirmée",
            f"{key} sera restauré depuis la copie datée {candidate['folder']}.\n\n"
            "Une sauvegarde de l'état actuel sera créée avant l'écriture.\n"
            "Aucun réglage valide ne sera écrasé, aucun historique de nettoyage supprimé.\n"
            "Confirmer ?",
            parent=self,
        ):
            return
        try:
            result = settings_repair.repair(key, candidate["path"])
        except Exception as exc:
            messagebox.showerror("Réparation", f"Restauration refusée :\n{exc}", parent=self)
            return
        self.preferences = settings.load()
        self._refresh_repair_ui()
        messagebox.showinfo(
            "Réparation",
            f"{key} restauré depuis {result['source']}.\n"
            f"Sauvegarde préalable : {result['backup_before']['date']}.\n"
            "Historique de nettoyage intact.",
            parent=self,
        )

    def _build_tools(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        card.pack(fill="x", padx=24, pady=(24, 12))
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card, text="OUTILS AVANCÉS", font=FONT_H2, text_color=COLORS["text"]
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 6))
        ctk.CTkLabel(
            card,
            text=(
                "Doublons : analyse des dossiers publics, suppression via la Corbeille seulement.\n"
                "Whitelist et quarantaine : applications protégées et suppression réversible.\n"
                "Journal : export TXT, JSON ou CSV de toutes les actions.\n"
                "Rapport HTML local et benchmark non destructif ci-dessous."
            ),
            font=FONT_BODY, text_color=COLORS["text_muted"],
            justify="left", anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 14))

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 18))
        ctk.CTkButton(
            actions, text=tr("ANALYSER LE STOCKAGE"), font=FONT_SMALL,
            anchor=rtl_anchor(), fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], height=34, corner_radius=12,
            command=lambda: self.show_view("storage"),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text=tr("ANALYSER LES DOUBLONS"), font=FONT_SMALL,
            anchor=rtl_anchor(), fg_color=tint(COLORS["green"], 0.18),
            hover_color=tint(COLORS["green"], 0.30),
            text_color=COLORS["green"], height=34, corner_radius=12,
            command=self._scan_duplicates,
        ).pack(side="left", padx=(0, 8))
        for label, command in (
            (tr("EXPORTER TXT"), self._export_log_txt),
            (tr("EXPORTER JSON"), self._export_log_json),
            (tr("EXPORTER CSV"), self._export_log_csv),
        ):
            ctk.CTkButton(
                actions, text=label, font=FONT_SMALL, height=34, corner_radius=12,
                anchor=rtl_anchor(), fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["text"],
                command=command,
            ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text="GÉNÉRER RAPPORT HTML LOCAL", font=FONT_SMALL,
            height=34, corner_radius=12,
            fg_color=tint(COLORS["green"], 0.18), border_width=1,
            border_color=tint(COLORS["green"], 0.45), text_color=COLORS["green"],
            command=self._export_html_report,
        ).pack(side="left", padx=(0, 8))

        # --------------------------------------------------------------
        # 5.9.0 — carte des 34 modules réels (recherche, filtre, détails).
        # --------------------------------------------------------------
        map_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        map_card.pack(fill="x", padx=24, pady=12)
        map_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            map_card, text=tr("CARTE DES MODULES"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            map_card,
            text=(
                "Tâches réelles de cleaner.get_tasks() : favori, étiquette, case cochée "
                "et dernier résultat lu dans le journal. Aucune donnée inventée, "
                "aucun identifiant modifié."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(), wraplength=880,
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 8))
        map_controls = ctk.CTkFrame(map_card, fg_color="transparent")
        map_controls.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.module_map_entry = ctk.CTkEntry(
            map_controls, textvariable=self.module_map_query, height=32,
            font=FONT_SMALL, placeholder_text="Rechercher un module", width=240,
        )
        self.module_map_entry.pack(side="left", padx=(0, 8))
        self.module_map_query.trace_add("write", lambda *_args: self._refresh_module_map())
        ctk.CTkOptionMenu(
            map_controls, variable=self.module_map_filter,
            values=("Tous", "Favoris", "Activées", "Désactivées", "Étiquetées"),
            height=30, font=FONT_SMALL, command=lambda _value: self._refresh_module_map(),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            map_controls, text=tr("ACTUALISER"), height=30, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._refresh_module_map,
        ).pack(side="left")
        # Canvas + scrollbar natifs : la grille ne fait pas grandir le scroll
        # parent, ce qui évite une récursion CTkScrollbar pendant les rebuilds.
        map_holder = ctk.CTkFrame(map_card, fg_color="transparent")
        map_holder.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 6))
        map_canvas = tk.Canvas(
            map_holder, height=300, highlightthickness=0, bd=0, bg=COLORS["bg"]
        )
        map_canvas.pack(side="left", fill="both", expand=True)
        map_scrollbar = tk.Scrollbar(
            map_holder, orient="vertical", command=map_canvas.yview
        )
        map_scrollbar.pack(side="right", fill="y")
        map_canvas.configure(yscrollcommand=map_scrollbar.set)
        self.module_map_grid = ctk.CTkFrame(map_canvas, fg_color="transparent")
        map_canvas.create_window((0, 0), window=self.module_map_grid, anchor="nw")
        self.module_map_grid.bind(
            "<Configure>",
            lambda _event: map_canvas.configure(scrollregion=map_canvas.bbox("all")),
        )
        self.module_map_status = ctk.CTkLabel(
            map_card, text="", font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.module_map_status.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 12))

        # --------------------------------------------------------------
        # 5.9.0 — historique local des suggestions (export + purge manuelle).
        # --------------------------------------------------------------
        history_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        history_card.pack(fill="x", padx=24, pady=12)
        history_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            history_card, text=tr("HISTORIQUE DES SUGGESTIONS"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            history_card,
            text=(
                "Décisions locales acceptées / ignorées, horodatées dans "
                "suggestion_history.json. Fichier distinct de clean_history.json. "
                "Aucune donnée envoyée."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(), wraplength=880,
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 8))
        self.suggestion_history_box = ctk.CTkTextbox(
            history_card, height=110, font=FONT_SMALL, wrap="word",
            fg_color=COLORS["bg"], border_width=1, border_color=COLORS["border"],
        )
        self.suggestion_history_box.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.suggestion_history_box.configure(state="disabled")
        history_actions = ctk.CTkFrame(history_card, fg_color="transparent")
        history_actions.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 12))
        for kind in ("TXT", "JSON", "CSV"):
            ctk.CTkButton(
                history_actions, text=f"{tr('EXPORTER')} {kind}", height=30,
                font=FONT_SMALL, fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["text"],
                command=lambda value=kind.lower(): self._export_suggestion_history(value),
            ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            history_actions, text="PURGER L'HISTORIQUE", height=30, font=FONT_SMALL,
            fg_color=tint(COLORS["danger"], 0.18), border_width=1,
            border_color=tint(COLORS["danger"], 0.45), text_color=COLORS["danger"],
            command=self._purge_suggestion_history,
        ).pack(side="left")

        # --------------------------------------------------------------
        # 5.9.0 — réparation locale des réglages corrompus.
        # --------------------------------------------------------------
        repair_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        repair_card.pack(fill="x", padx=24, pady=12)
        repair_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            repair_card, text=tr("RÉPARATION LOCALE DES RÉGLAGES"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
        self.repair_status = ctk.CTkTextbox(
            repair_card, height=110, font=FONT_SMALL, wrap="word",
            fg_color=COLORS["bg"], border_width=1, border_color=COLORS["border"],
        )
        self.repair_status.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.repair_status.configure(state="disabled")
        repair_controls = ctk.CTkFrame(repair_card, fg_color="transparent")
        repair_controls.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 12))
        ctk.CTkButton(
            repair_controls, text=tr("ANALYSER"), height=30, font=FONT_SMALL,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], command=self._refresh_repair_ui,
        ).pack(side="left", padx=(0, 8))
        self.repair_file_combo = ctk.CTkComboBox(
            repair_controls, variable=self.repair_choice,
            values=list(settings_repair.FILES), state="readonly",
            height=30, font=FONT_SMALL, width=190,
            command=lambda _value: self._on_repair_file_change(),
        )
        self.repair_file_combo.pack(side="left", padx=(0, 8))
        self.repair_backup_combo = ctk.CTkComboBox(
            repair_controls, variable=self.repair_backup_choice,
            values=["(aucune sauvegarde)"], state="readonly",
            height=30, font=FONT_SMALL, width=260,
        )
        self.repair_backup_combo.pack(side="left", padx=(0, 8))
        self.repair_restore_button = ctk.CTkButton(
            repair_controls, text="RESTAURER LA SAUVEGARDE", height=30, font=FONT_SMALL,
            fg_color=tint(COLORS["danger"], 0.18), border_width=1,
            border_color=tint(COLORS["danger"], 0.45), text_color=COLORS["danger"],
            command=self._restore_settings_backup,
        )
        self.repair_restore_button.pack(side="left")

        dup_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        dup_card.pack(fill="x", padx=24, pady=12)
        dup_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            dup_card, text="DOUBLONS — DOSSIERS PUBLICS", font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            dup_card,
            text=(
                "Deux modes coexistent : hash SHA-256 (contenu identique) et nom proche "
                "(similarité). Fichiers de 4 Ko à 512 Mo dans les dossiers publics uniquement. "
                "Aucune case n'est cochée automatiquement."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 10))

        mode_row = ctk.CTkFrame(dup_card, fg_color="transparent")
        mode_row.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        ctk.CTkLabel(
            mode_row, text=tr("MODE DOUBLONS"), font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(),
        ).pack(side="left", padx=(0, 8))
        for label, value in ((tr("HASH SHA-256"), "hash"), (tr("NOM PROCHE (FLOU)"), "fuzzy")):
            ctk.CTkRadioButton(
                mode_row, text=label, variable=self.duplicate_mode, value=value,
                font=FONT_SMALL, fg_color=COLORS["accent"],
                hover_color=tint(COLORS["accent"], 0.7),
            ).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(
            mode_row, text=tr("SEUIL DE SIMILARITÉ"), font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(),
        ).pack(side="left", padx=(12, 6))
        ctk.CTkOptionMenu(
            mode_row, values=("0.80", "0.86", "0.90", "0.95"),
            variable=self.duplicate_threshold, width=80, height=28, font=FONT_SMALL,
        ).pack(side="left")

        dup_actions = ctk.CTkFrame(dup_card, fg_color="transparent")
        dup_actions.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.duplicate_start_button = ctk.CTkButton(
            dup_actions, text=tr("ANALYSER LES DOUBLONS"), font=FONT_SMALL, height=30,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], anchor=rtl_anchor(), command=self._scan_duplicates,
        )
        self.duplicate_start_button.pack(side="left", padx=(0, 8))
        self.duplicate_stop_button = ctk.CTkButton(
            dup_actions, text="ARRÊTER LE SCAN", font=FONT_SMALL, height=30,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text_muted"],
            state="disabled", command=self._cancel_duplicate_scan,
        )
        self.duplicate_stop_button.pack(side="left", padx=(0, 8))
        self.duplicate_recycle_button = ctk.CTkButton(
            dup_actions, text="→ CORBEILLE (SÉLECTION)", font=FONT_SMALL, height=30,
            fg_color=tint(COLORS["danger"], 0.18), border_width=1,
            border_color=tint(COLORS["danger"], 0.45), text_color=COLORS["danger"],
            anchor=rtl_anchor(), command=self._recycle_duplicates,
        )
        self.duplicate_recycle_button.pack(side="left")

        self.duplicate_progress = ctk.CTkProgressBar(
            dup_card, height=8, progress_color=COLORS["accent"], fg_color=COLORS["border"],
        )
        self.duplicate_progress.set(0)
        self.duplicate_progress.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 6))
        self.duplicate_status = ctk.CTkLabel(
            dup_card,
            text=tr("Aucune case n'est cochée automatiquement — choisis les fichiers à envoyer à la corbeille."),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.duplicate_status.grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 8))

        self.duplicate_list = ModernList(
            dup_card,
            columns=[
                {"key": "score", "label": "MODE / SCORE", "width": 110, "font": FONT_SMALL},
                {"key": "hash", "label": "SHA-256", "width": 138, "font": FONT_SMALL},
                {"key": "size", "label": "TAILLE", "width": 90, "font": FONT_SMALL},
                {"key": "count", "label": "COPIES", "width": 66, "font": FONT_SMALL},
                {"key": "path", "label": "CHEMIN (PREMIER FICHIER)", "font": FONT_SMALL},
            ],
            row_height=30, height=210,
            on_select=self._on_duplicate_select,
        )
        self.duplicate_list.grid(row=6, column=0, sticky="ew", padx=10, pady=(0, 4))
        self.duplicate_count_label = ctk.CTkLabel(
            dup_card, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.duplicate_count_label.grid(row=7, column=0, sticky="ew", padx=20, pady=(0, 12))

        # --------------------------------------------------------------
        # 5.4.0 — comparateur de dossiers (lecture seule, jamais de suppression)
        # --------------------------------------------------------------
        compare_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        compare_card.pack(fill="x", padx=24, pady=12)
        compare_card.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkLabel(
            compare_card, text=tr("COMPARATEUR DE DOSSIERS (LECTURE SEULE)"),
            font=FONT_H2, text_color=COLORS["text"],
            anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            compare_card,
            text=(
                "Comparaison récursive : tailles et dates réelles, SHA-256 uniquement pour "
                "les fichiers de même taille. Dossiers utilisateur ou lecteurs amovibles sûrs. "
                "Aucune suppression depuis ce panneau."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=20, pady=(0, 10))
        for column, (label, variable, command) in enumerate(
            (
                (tr("DOSSIER GAUCHE"), self.compare_left_var,
                 lambda: self._choose_compare_folder("left")),
                (tr("DOSSIER DROIT"), self.compare_right_var,
                 lambda: self._choose_compare_folder("right")),
            )
        ):
            ctk.CTkLabel(
                compare_card, text=label, font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor=rtl_anchor(),
            ).grid(row=2, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8))
            entry = ctk.CTkEntry(
                compare_card, textvariable=variable, height=32, font=FONT_SMALL,
                fg_color=COLORS["bg"], border_color=COLORS["border"],
                text_color=COLORS["text"], corner_radius=10,
            )
            entry.grid(row=3, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8))
            ctk.CTkButton(
                compare_card, text=tr("CHOISIR LE DOSSIER GAUCHE") if column == 0
                else tr("CHOISIR LE DOSSIER DROIT"),
                height=30, font=FONT_SMALL, anchor=rtl_anchor(),
                fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["text"],
                command=command,
            ).grid(row=4, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8), pady=(4, 6))
        compare_actions = ctk.CTkFrame(compare_card, fg_color="transparent")
        compare_actions.grid(row=5, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 8))
        self.compare_start_button = ctk.CTkButton(
            compare_actions, text=tr("COMPARER"), height=32, font=FONT_SMALL,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], anchor=rtl_anchor(),
            command=self._start_compare,
        )
        self.compare_start_button.pack(side="left", padx=(0, 8))
        self.compare_stop_button = ctk.CTkButton(
            compare_actions, text=tr("ARRÊTER LA COMPARAISON"), height=32,
            font=FONT_SMALL, fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            state="disabled", command=self._cancel_compare,
        )
        self.compare_stop_button.pack(side="left")
        self.compare_progress = ctk.CTkProgressBar(
            compare_card, height=8, progress_color=COLORS["accent"], fg_color=COLORS["border"],
        )
        self.compare_progress.set(0)
        self.compare_progress.grid(row=6, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 6))
        self.compare_status = ctk.CTkLabel(
            compare_card, text="Prêt.", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.compare_status.grid(row=7, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 8))
        self.compare_boxes: dict[str, ctk.CTkTextbox] = {}
        for index, (key, title) in enumerate(
            (
                ("left_only", "SEULEMENT À GAUCHE"),
                ("right_only", "SEULEMENT À DROITE"),
                ("different", "DIFFÉRENTS"),
                ("identical", "IDENTIQUES"),
            )
        ):
            column, row = index % 2, index // 2
            frame = ctk.CTkFrame(
                compare_card, fg_color=COLORS["bg"], corner_radius=12,
                border_width=1, border_color=COLORS["border"],
            )
            frame.grid(row=8 + row, column=column, sticky="nsew",
                       padx=(20 if column == 0 else 8, 8), pady=(0, 10))
            frame.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                frame, text=tr(title), font=FONT_H3, text_color=COLORS["text"],
                anchor=rtl_anchor(), justify=rtl_justify(),
            ).grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 2))
            box = ctk.CTkTextbox(
                frame, height=110, font=FONT_SMALL,
                fg_color=COLORS["panel"], text_color=COLORS["text"],
                border_width=1, border_color=COLORS["border"],
            )
            box.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 10))
            box.configure(state="disabled")
            self.compare_boxes[key] = box

        # --------------------------------------------------------------
        # Filtres réels : aucun nouveau scan, uniquement les résultats
        # déjà calculés (StorageScanner + doublons).
        # --------------------------------------------------------------
        filter_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        filter_card.pack(fill="x", padx=24, pady=12)
        filter_card.grid_columnconfigure((0, 1, 2, 3), weight=1)
        ctk.CTkLabel(
            filter_card, text="FILTRES DE FICHIERS — RÉSULTATS DU SCAN",
            font=FONT_H2, text_color=COLORS["text"],
        ).grid(row=0, column=0, columnspan=4, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            filter_card,
            text=(
                "S'appliquent aux fichiers déjà trouvés par STOCKAGE et aux groupes de doublons. "
                "Aucune valeur n'est estimée ; la taille et la date viennent du scan ou du "
                "système de fichiers. Whitelist et Corbeille inchangées."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify="left", anchor="w",
        ).grid(row=1, column=0, columnspan=4, sticky="w", padx=20, pady=(0, 10))
        for column, (label, variable, placeholder) in enumerate(
            (
                ("EXTENSIONS À INCLURE", self.filter_include_var, ".jpg,.png,.apk"),
                ("EXTENSIONS À EXCLURE", self.filter_exclude_var, ".tmp,.log"),
                ("TAILLE MIN (Mo)", self.filter_min_var, "0"),
                ("ÂGE MAX (jours)", self.filter_age_var, "30"),
            )
        ):
            ctk.CTkLabel(
                filter_card, text=label, font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="w",
            ).grid(row=2, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8))
            ctk.CTkEntry(
                filter_card, textvariable=variable, placeholder_text=placeholder,
                height=34, font=FONT_SMALL,
                fg_color=COLORS["bg"], border_color=COLORS["border"],
                text_color=COLORS["text"], corner_radius=10,
            ).grid(row=3, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8), pady=(0, 8))
        filter_actions = ctk.CTkFrame(filter_card, fg_color="transparent")
        filter_actions.grid(row=4, column=0, columnspan=4, sticky="ew", padx=20, pady=(0, 8))
        ctk.CTkButton(
            filter_actions, text="APPLIQUER LES FILTRES", font=FONT_SMALL, height=32,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], command=self._apply_file_filters,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            filter_actions, text="RÉINITIALISER", font=FONT_SMALL, height=32,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._reset_file_filters,
        ).pack(side="left")
        self.filter_status = ctk.CTkLabel(
            filter_card, text="", font=FONT_SMALL,
            text_color=COLORS["accent"], anchor="w",
        )
        self.filter_status.grid(row=5, column=0, columnspan=4, sticky="ew", padx=20, pady=(0, 10))
        filtered_lists = ctk.CTkFrame(filter_card, fg_color="transparent")
        filtered_lists.grid(row=6, column=0, columnspan=4, sticky="ew", padx=12, pady=(0, 12))
        filtered_lists.grid_columnconfigure((0, 1), weight=1)
        for column, (title, attribute) in enumerate(
            (("GROS FICHIERS FILTRÉS", "filtered_files_list"),
             ("ANCIENS FICHIERS FILTRÉS", "old_files_list"))
        ):
            frame = ctk.CTkFrame(
                filtered_lists, fg_color=COLORS["bg"], corner_radius=14,
                border_width=1, border_color=COLORS["border"],
            )
            frame.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0))
            frame.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                frame, text=title, font=FONT_H3, text_color=COLORS["text"], anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 2))
            empty_label = ctk.CTkLabel(
                frame, text="", font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="w",
            )
            empty_label.grid(row=1, column=0, sticky="ew", padx=12)
            setattr(self, "filtered_empty_label" if column == 0 else "old_empty_label", empty_label)
            listing = ModernList(
                frame,
                columns=[
                    {"key": "name", "label": "FICHIER"},
                    {"key": "size", "label": "TAILLE", "width": 90},
                    {"key": "modified", "label": "MODIFIÉ", "width": 100},
                ],
                row_height=28, height=170,
            )
            listing.grid(row=2, column=0, sticky="ew", padx=6, pady=(2, 10))
            setattr(self, attribute, listing)

        # --------------------------------------------------------------
        # Benchmark local : fichier temporaire supprimé à la fin, annulable.
        # Aucun score comparatif : seulement des mesures réelles (durées,
        # débits, itérations CPU, mémoire psutil).
        # --------------------------------------------------------------
        bench_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        bench_card.pack(fill="x", padx=24, pady=12)
        bench_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            bench_card, text="BENCHMARK LOCAL — NON DESTRUCTIF", font=FONT_H2,
            text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            bench_card,
            text=(
                "Écriture/lecture séquentielles d'un fichier temporaire dans "
                "%APPDATA%\\The Golden Clean\\benchmark (16 / 64 / 256 Mo), boucle CPU "
                "entière chronométrée et mémoire via psutil. Le fichier est supprimé à la "
                "fin, même en cas d'annulation. Aucun fichier utilisateur ou système touché, "
                "aucun score comparatif inventé. Rendu compatible performance / faible encre."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify="left", anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 10))
        bench_actions = ctk.CTkFrame(bench_card, fg_color="transparent")
        bench_actions.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.benchmark_start_button = ctk.CTkButton(
            bench_actions, text="DÉMARRER LE BENCHMARK", font=FONT_SMALL, height=32,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], command=self._start_benchmark,
        )
        self.benchmark_start_button.pack(side="left", padx=(0, 8))
        self.benchmark_cancel_button = ctk.CTkButton(
            bench_actions, text="ANNULER", font=FONT_SMALL, height=32,
            fg_color=COLORS["danger"], hover_color=COLORS["danger_hover"],
            text_color=COLORS["bg"], state="disabled", command=self._cancel_benchmark,
        )
        self.benchmark_cancel_button.pack(side="left", padx=(0, 12))
        ctk.CTkCheckBox(
            bench_actions, text="INCLURE DANS LE RAPPORT HTML",
            variable=self.benchmark_include_var, font=FONT_SMALL,
            checkbox_width=14, checkbox_height=14, fg_color=COLORS["accent"],
            hover_color=tint(COLORS["accent"], 0.7), text_color=COLORS["text"],
        ).pack(side="left")
        self.benchmark_progress = ctk.CTkProgressBar(
            bench_card, height=10, progress_color=COLORS["accent"],
            fg_color=COLORS["border"],
        )
        self.benchmark_progress.set(0)
        self.benchmark_progress.grid(row=3, column=0, sticky="ew", padx=20, pady=(4, 6))
        self.benchmark_status = ctk.CTkLabel(
            bench_card, text="Prêt.", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.benchmark_status.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.benchmark_list = ModernList(
            bench_card,
            columns=[
                {"key": "test", "label": "TEST", "width": 90, "font": FONT_SMALL},
                {"key": "param", "label": "PARAMÈTRE", "width": 160, "font": FONT_SMALL},
                {"key": "duree", "label": "DURÉE", "width": 90, "font": FONT_SMALL},
                {"key": "debit", "label": "DÉBIT", "width": 120, "font": FONT_SMALL},
                {"key": "detail", "label": "DÉTAIL (MESURES RÉELLES)", "font": FONT_SMALL},
            ],
            row_height=28, height=150,
        )
        self.benchmark_list.grid(row=5, column=0, sticky="ew", padx=10, pady=(0, 14))

        # --------------------------------------------------------------
        # Synchronisation locale LAN — aucun envoi automatique.
        # --------------------------------------------------------------
        lan_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        lan_card.pack(fill="x", padx=24, pady=12)
        lan_card.grid_columnconfigure((0, 1, 2), weight=1)
        ctk.CTkLabel(
            lan_card, text="SYNC LOCALE LAN — PC ↔ ANDROID", font=FONT_H2,
            text_color=COLORS["text"],
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            lan_card,
            text=(
                "Serveur HTTP local sur une IP privée, avec jeton aléatoire affiché une seule fois "
                "(en-tête X-TGC-Token). Uniquement settings / profils / historique : jamais le "
                "journal, les secrets ou des fichiers système. Aucune découverte Internet, aucun "
                "envoi automatique. PULL et PUSH demandent confirmation et sauvegardent avant "
                "écrasement. Ce n'est PAS un contrôle à distance."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify="left", anchor="w",
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=20, pady=(0, 10))
        for column, (label, variable, placeholder) in enumerate(
            (("IP LOCALE (SERVEUR)", self.lan_host_var, "192.168.1.10"),
             ("PORT", self.lan_port_var, "8420"),
             ("", None, ""))
        ):
            if variable is None:
                continue
            ctk.CTkLabel(
                lan_card, text=label, font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="w",
            ).grid(row=2, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8))
            ctk.CTkEntry(
                lan_card, textvariable=variable, placeholder_text=placeholder,
                height=32, font=FONT_SMALL, fg_color=COLORS["bg"],
                border_color=COLORS["border"], text_color=COLORS["text"],
                corner_radius=10,
            ).grid(row=3, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8))
        self.lan_start_button = ctk.CTkButton(
            lan_card, text="DÉMARRER LE SERVEUR", font=FONT_SMALL, height=32,
            fg_color=tint(COLORS["green"], 0.18), border_width=1,
            border_color=tint(COLORS["green"], 0.45), text_color=COLORS["green"],
            command=self._lan_start,
        )
        self.lan_start_button.grid(row=4, column=0, sticky="w", padx=20, pady=(10, 4))
        ctk.CTkButton(
            lan_card, text="ARRÊTER LE SERVEUR", font=FONT_SMALL, height=32,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._lan_stop,
        ).grid(row=4, column=1, sticky="w", padx=8, pady=(10, 4))
        self.lan_status_label = ctk.CTkLabel(
            lan_card, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.lan_status_label.grid(row=5, column=0, columnspan=3, sticky="ew", padx=20, pady=(0, 10))
        ctk.CTkLabel(
            lan_card, text="PAIR — IP / PORT / JETON", font=FONT_H3,
            text_color=COLORS["text"], anchor="w",
        ).grid(row=6, column=0, columnspan=3, sticky="w", padx=20, pady=(4, 6))
        for column, (label, variable, placeholder) in enumerate(
            (("IP DU PAIR", self.lan_peer_host_var, "192.168.1.11"),
             ("PORT DU PAIR", self.lan_peer_port_var, "8420"),
             ("JETON DU PAIR", self.lan_peer_token_var, "jeton affiché par le pair"))
        ):
            ctk.CTkLabel(
                lan_card, text=label, font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="w",
            ).grid(row=7, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8))
            ctk.CTkEntry(
                lan_card, textvariable=variable, placeholder_text=placeholder,
                height=32, font=FONT_SMALL, fg_color=COLORS["bg"],
                border_color=COLORS["border"], text_color=COLORS["text"],
                corner_radius=10, show="*" if column == 2 else "",
            ).grid(row=8, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8))
        lan_actions = ctk.CTkFrame(lan_card, fg_color="transparent")
        lan_actions.grid(row=9, column=0, columnspan=3, sticky="ew", padx=20, pady=(12, 16))
        ctk.CTkButton(
            lan_actions, text="PULL (RECEVOIR)", font=FONT_SMALL, height=34,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], command=self._lan_pull,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            lan_actions, text="PUSH (ENVOYER)", font=FONT_SMALL, height=34,
            fg_color=tint(COLORS["green"], 0.18), border_width=1,
            border_color=tint(COLORS["green"], 0.45), text_color=COLORS["green"],
            command=self._lan_push,
        ).pack(side="left")
        self._refresh_lan_ui()

        info = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        info.pack(fill="x", padx=24, pady=12)
        tasks = cleaner.get_tasks()
        protected = []
        try:
            data = json.loads(config.WHITELIST_FILE.read_text(encoding="utf-8"))
            protected = data.get("protected", data) if isinstance(data, dict) else data
        except Exception:
            pass
        count = len(protected) if isinstance(protected, (list, dict)) else 0
        for label, value in (
            ("Modules de nettoyage", str(len(tasks))),
            ("Catégories de tâches", str(len({t.category for t in tasks}))),
            ("Applications protégées", str(count)),
            ("Suppression réversible", "Corbeille Windows"),
        ):
            row = ctk.CTkFrame(info, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=6)
            ctk.CTkLabel(
                row, text=label, font=FONT_BODY, text_color=COLORS["text_muted"], anchor="w"
            ).pack(side="left")
            ctk.CTkLabel(
                row, text=value, font=FONT_H3, text_color=COLORS["accent"]
            ).pack(side="right")

        history = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        history.pack(fill="x", padx=24, pady=(12, 24))
        history.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            history, text="HISTORIQUE DES VERSIONS", font=FONT_H2,
            text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 6))
        self.history_box = ctk.CTkTextbox(
            history, height=100, font=FONT_MONO,
            fg_color=COLORS["bg"], text_color=COLORS["text_muted"],
        )
        self.history_box.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 18))
        self._refresh_history()

        # --------------------------------------------------------------
        # 5.5.0 — Corbeille intégrée : lecture seule + restauration via le
        # verbe Shell, vidage explicite. Jamais de suppression directe.
        # --------------------------------------------------------------
        bin_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        bin_card.pack(fill="x", padx=24, pady=12)
        bin_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            bin_card, text=tr("CORBEILLE INTÉGRÉE"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            bin_card,
            text=(
                "Éléments réels de la Corbeille Windows (Shell.Application). "
                "Aucune suppression directe : restauration par verbe Shell, "
                "vidage par Clear-RecycleBin -Force après confirmation explicite."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 10))
        bin_actions = ctk.CTkFrame(bin_card, fg_color="transparent")
        bin_actions.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.recycle_refresh_button = ctk.CTkButton(
            bin_actions, text=tr("ACTUALISER LA CORBEILLE"), font=FONT_SMALL, height=30,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], anchor=rtl_anchor(), command=self._refresh_recycle_ui,
        )
        self.recycle_refresh_button.pack(side="left", padx=(0, 8))
        self.recycle_restore_button = ctk.CTkButton(
            bin_actions, text=tr("RESTAURER LA SÉLECTION"), font=FONT_SMALL, height=30,
            fg_color=tint(COLORS["green"], 0.18), border_width=1,
            border_color=tint(COLORS["green"], 0.45), text_color=COLORS["green"],
            anchor=rtl_anchor(), command=self._restore_recycle_selected,
        )
        self.recycle_restore_button.pack(side="left", padx=(0, 8))
        self.recycle_empty_button = ctk.CTkButton(
            bin_actions, text=tr("VIDER LA CORBEILLE"), font=FONT_SMALL, height=30,
            fg_color=tint(COLORS["danger"], 0.18), border_width=1,
            border_color=tint(COLORS["danger"], 0.45), text_color=COLORS["danger"],
            anchor=rtl_anchor(), command=self._empty_recycle_bin,
        )
        self.recycle_empty_button.pack(side="left")
        self.recycle_status = ctk.CTkLabel(
            bin_card, text="Corbeille non lue.", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.recycle_status.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.recycle_list = ModernList(
            bin_card,
            columns=[
                {"key": "name", "label": "ÉLÉMENT", "width": 190, "font": FONT_SMALL},
                {"key": "original", "label": "EMPLACEMENT D'ORIGINE", "font": FONT_SMALL},
                {"key": "size", "label": "TAILLE", "width": 90, "font": FONT_SMALL},
                {"key": "deleted", "label": "SUPPRIMÉ", "width": 120, "font": FONT_SMALL},
            ],
            row_height=30, height=190,
            on_select=lambda row: setattr(self, "selected_recycle_index", row.get("_index")),
        )
        self.recycle_list.grid(row=4, column=0, sticky="ew", padx=10, pady=(0, 16))

        # --------------------------------------------------------------
        # 5.5.0 — carte thermique bornée, alimentée par des tailles réelles.
        # Aucune action destructive depuis cette carte.
        # --------------------------------------------------------------
        heat_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        heat_card.pack(fill="x", padx=24, pady=12)
        heat_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            heat_card, text=tr("CARTE THERMIQUE DES DOSSIERS"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            heat_card,
            text=(
                "Treemap en lecture seule, limitée à "
                f"{config.HEATMAP_MAX_FOLDERS} dossiers et "
                f"{config.HEATMAP_MAX_DEPTH} niveaux. Tailles réelles mesurées à la demande, "
                "annulables. Survole une tuile pour voir le chemin complet."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 10))
        heat_toolbar = ctk.CTkFrame(heat_card, fg_color="transparent")
        heat_toolbar.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        ctk.CTkEntry(
            heat_toolbar, textvariable=self.heat_root_var, height=30, font=FONT_SMALL,
            placeholder_text="Racine à analyser", fg_color=COLORS["bg"],
            border_color=COLORS["border"], text_color=COLORS["text"],
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.heat_start_button = ctk.CTkButton(
            heat_toolbar, text=tr("ANALYSER LA CARTE"), font=FONT_SMALL, height=30,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], anchor=rtl_anchor(), command=self._heat_analyze,
        )
        self.heat_start_button.pack(side="left", padx=(0, 8))
        self.heat_stop_button = ctk.CTkButton(
            heat_toolbar, text=tr("ARRÊTER"), font=FONT_SMALL, height=30,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            state="disabled", command=self._heat_cancel,
        )
        self.heat_stop_button.pack(side="left")
        self.heat_progress = ctk.CTkProgressBar(
            heat_card, height=8, progress_color=COLORS["accent"], fg_color=COLORS["border"],
        )
        self.heat_progress.set(0)
        self.heat_progress.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 6))
        self.heat_status = ctk.CTkLabel(
            heat_card, text="Aucune mesure en cours.", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.heat_status.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.heatmap = FolderTreemap(heat_card, height=260)
        self.heatmap.grid(row=5, column=0, sticky="ew", padx=12, pady=(0, 16))

        # --------------------------------------------------------------
        # 5.5.0 — historique filtrable des changements de réglages.
        # --------------------------------------------------------------
        sh_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        sh_card.pack(fill="x", padx=24, pady=(12, 12))
        sh_card.grid_columnconfigure((0, 1, 2, 3), weight=1)
        ctk.CTkLabel(
            sh_card, text=tr("HISTORIQUE DES RÉGLAGES"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=0, column=0, columnspan=4, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            sh_card,
            text=(
                "Chaque ligne provient de settings_history.json : horodatage ISO, clé, "
                "ancienne valeur, nouvelle valeur et source. Fichier local, jamais exporté "
                "automatiquement."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=1, column=0, columnspan=4, sticky="w", padx=20, pady=(0, 10))
        for column, (label, variable, placeholder) in enumerate(
            (
                ("RECHERCHE", self.settings_history_search_var, "Texte, valeur…"),
                ("DU (AAAA-MM-JJ)", self.settings_history_start_var, "2026-01-01"),
                ("AU (AAAA-MM-JJ)", self.settings_history_end_var, "2026-12-31"),
            )
        ):
            field = ctk.CTkEntry(
                sh_card, textvariable=variable, height=30, font=FONT_SMALL,
                placeholder_text=placeholder, fg_color=COLORS["bg"],
                border_color=COLORS["border"], text_color=COLORS["text"],
            )
            field.grid(row=2, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8))
            field.bind("<KeyRelease>", self._on_settings_history_filter_change)
            ctk.CTkLabel(
                sh_card, text=label, font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="w",
            ).grid(row=3, column=column, sticky="ew", padx=(20 if column == 0 else 8, 8))
        self.settings_history_key_combo = ctk.CTkComboBox(
            sh_card, variable=self.settings_history_key_var, values=["TOUTES"],
            state="readonly", height=30, font=FONT_SMALL,
            command=self._on_settings_history_filter_change,
        )
        self.settings_history_key_combo.grid(row=2, column=3, sticky="ew", padx=(8, 20))
        self.settings_history_source_combo = ctk.CTkComboBox(
            sh_card, variable=self.settings_history_source_var, values=["TOUTES"],
            state="readonly", height=30, font=FONT_SMALL,
            command=self._on_settings_history_filter_change,
        )
        self.settings_history_source_combo.grid(row=4, column=0, sticky="ew", padx=(20, 8))
        sh_actions = ctk.CTkFrame(sh_card, fg_color="transparent")
        sh_actions.grid(row=4, column=1, columnspan=3, sticky="ew", padx=8)
        ctk.CTkButton(
            sh_actions, text=tr("APPLIQUER LES FILTRES"), font=FONT_SMALL, height=30,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], command=self._refresh_settings_history_ui,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            sh_actions, text=tr("RÉINITIALISER"), font=FONT_SMALL, height=30,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._reset_settings_history_filters,
        ).pack(side="left", padx=(0, 8))
        for kind, label in (("txt", "EXPORTER TXT"), ("json", "EXPORTER JSON"), ("csv", "EXPORTER CSV")):
            ctk.CTkButton(
                sh_actions, text=tr(label), font=FONT_SMALL, height=30,
                fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["text"],
                command=lambda item=kind: self._export_settings_history(item),
            ).pack(side="left", padx=(0, 8))
        self.settings_history_status = ctk.CTkLabel(
            sh_card, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.settings_history_status.grid(
            row=5, column=0, columnspan=4, sticky="ew", padx=20, pady=(6, 2)
        )
        self.settings_history_list = ModernList(
            sh_card,
            columns=[
                {"key": "timestamp", "label": "HORODATAGE", "width": 150, "font": FONT_SMALL},
                {"key": "key", "label": "CLÉ", "width": 120, "font": FONT_SMALL},
                {"key": "old", "label": "ANCIENNE VALEUR", "width": 150, "font": FONT_SMALL},
                {"key": "new", "label": "NOUVELLE VALEUR", "width": 150, "font": FONT_SMALL},
                {"key": "source", "label": "SOURCE", "font": FONT_SMALL},
            ],
            row_height=30, height=200,
        )
        self.settings_history_list.grid(
            row=6, column=0, columnspan=4, sticky="ew", padx=10, pady=(0, 16)
        )
        self._refresh_settings_history_ui()

        # --------------------------------------------------------------
        # 5.7.0 — journal local des permissions : événements réels uniquement.
        # --------------------------------------------------------------
        perm_card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        perm_card.pack(fill="x", padx=24, pady=(0, 24))
        perm_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            perm_card, text=tr("JOURNAL DES PERMISSIONS"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            perm_card,
            text=(
                "Horodatage ISO, type, action, statut et détail. Élévations UAC, accès "
                "USB/LAN, notifications, imports non signés et services internes. "
                "Aucune télémétrie : fichier local, export manuel seulement."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(), wraplength=820,
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 10))
        perm_actions = ctk.CTkFrame(perm_card, fg_color="transparent")
        perm_actions.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        ctk.CTkButton(
            perm_actions, text=tr("ACTUALISER"), font=FONT_SMALL, height=30,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], anchor=rtl_anchor(),
            command=self._refresh_permission_ui,
        ).pack(side="left", padx=(0, 8))
        for kind, label in (
            ("txt", tr("EXPORTER TXT")), ("json", tr("EXPORTER JSON")),
            ("csv", tr("EXPORTER CSV")),
        ):
            ctk.CTkButton(
                perm_actions, text=label, font=FONT_SMALL, height=30,
                fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["text"],
                anchor=rtl_anchor(),
                command=lambda value=kind: self._export_permission_log(value),
            ).pack(side="left", padx=(0, 8))
        self.permission_status = ctk.CTkLabel(
            perm_card, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.permission_status.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 6))
        self.permission_list = ModernList(
            perm_card,
            columns=[
                {"key": "timestamp", "label": "HORODATAGE", "width": 150, "font": FONT_SMALL},
                {"key": "type", "label": "TYPE", "width": 120, "font": FONT_SMALL},
                {"key": "action", "label": "ACTION", "width": 190, "font": FONT_SMALL},
                {"key": "status", "label": "STATUT", "width": 100, "font": FONT_SMALL},
                {"key": "detail", "label": "DÉTAIL", "font": FONT_SMALL},
            ],
            row_height=30, height=180,
        )
        self.permission_list.grid(
            row=4, column=0, sticky="ew", padx=10, pady=(0, 16)
        )
        self._refresh_permission_ui()

    def _refresh_permission_ui(self) -> None:
        """Recharge le journal local sans rien inventer ni rien envoyer."""
        listing = getattr(self, "permission_list", None)
        if not self._alive(listing):
            return
        entries = list(reversed(permission_log.load()))
        listing.set_rows(entries)
        status = getattr(self, "permission_status", None)
        if self._alive(status):
            status.configure(
                text=(
                    f"{len(entries)} événement(s) réel(s) — "
                    "%APPDATA%\\The Golden Clean\\permission_history.json"
                    if entries else "Aucun événement enregistré pour le moment."
                )
            )

    def _export_permission_log(self, kind: str) -> None:
        """Export manuel TXT / JSON / CSV du journal local."""
        kind = kind if kind in ("txt", "json", "csv") else "txt"
        suffix, filetypes = {
            "txt": (".txt", (("Fichiers texte", "*.txt"),)),
            "json": (".json", (("Fichiers JSON", "*.json"),)),
            "csv": (".csv", (("Fichiers CSV", "*.csv"),)),
        }.get(kind, (".txt", (("Fichiers texte", "*.txt"),)))
        target = filedialog.asksaveasfilename(
            parent=self, title="Exporter le journal des permissions",
            defaultextension=suffix, initialfile=f"permission_history{suffix}",
            filetypes=filetypes,
        )
        if not target:
            return
        try:
            entries = permission_log.load()
            content = {
                "txt": permission_log.export_text,
                "json": permission_log.export_json,
                "csv": permission_log.export_csv,
            }[kind](entries)
            temporary = Path(str(target) + ".tmp")
            temporary.write_text(content, encoding="utf-8", newline="")
            temporary.replace(target)
            log(f"Journal permissions exporté ({kind}) : {target}")
            status = getattr(self, "permission_status", None)
            if self._alive(status):
                status.configure(text=f"Export {kind.upper()} terminé : {target}")
        except Exception as exc:
            log(f"Export journal permissions impossible : {exc}", "WARNING")
            messagebox.showerror("Export", f"Export impossible :\n{exc}", parent=self)

    def _refresh_history(self) -> None:
        """Recharge l'historique dans la zone en lecture seule."""
        if not hasattr(self, "history_box"):
            return
        entries = list(reversed(version_history.load_history()))
        self.history_box.configure(state="normal")
        self.history_box.delete("1.0", "end")
        self.history_box.insert(
            "1.0",
            "\n".join(
                f"{entry['version']}  ·  {entry['date'] or 'date inconnue'}"
                for entry in entries
            ) or "Aucune version enregistrée.",
        )
        self.history_box.configure(state="disabled")

    # ==================================================================
    # 5.5.0 — historique des réglages (consultation filtrable + exports)
    # ==================================================================
    def _on_settings_history_filter_change(self, *_args) -> None:
        if self.settings_history_filter_timer:
            try:
                self.after_cancel(self.settings_history_filter_timer)
            except Exception:
                pass
        self.settings_history_filter_timer = self.after(
            self._search_debounce_ms(), self._refresh_settings_history_ui
        )

    def _reset_settings_history_filters(self) -> None:
        self.settings_history_search_var.set("")
        self.settings_history_start_var.set("")
        self.settings_history_end_var.set("")
        self.settings_history_key_var.set("TOUTES")
        self.settings_history_source_var.set("TOUTES")
        self._refresh_settings_history_ui()

    def _settings_history_filtered(self) -> tuple[list[dict], list[dict]]:
        entries = settings_history.load()
        return entries, settings_history.filter_entries(
            entries,
            key="" if self.settings_history_key_var.get() == "TOUTES" else self.settings_history_key_var.get(),
            source="" if self.settings_history_source_var.get() == "TOUTES" else self.settings_history_source_var.get(),
            text=self.settings_history_search_var.get(),
            start=self.settings_history_start_var.get(),
            end=self.settings_history_end_var.get(),
        )

    def _refresh_settings_history_ui(self) -> None:
        self.settings_history_filter_timer = None
        listing = getattr(self, "settings_history_list", None)
        if not self._alive(listing):
            return
        entries, filtered = self._settings_history_filtered()
        values_keys = ["TOUTES"] + sorted({str(item["key"]) for item in entries})
        values_sources = ["TOUTES"] + sorted({str(item["source"]) for item in entries})
        for combo, variable, values in (
            (self.settings_history_key_combo, self.settings_history_key_var, values_keys),
            (self.settings_history_source_combo, self.settings_history_source_var, values_sources),
        ):
            if not self._alive(combo):
                continue
            combo.configure(values=values)
            if variable.get() not in values:
                variable.set("TOUTES")

        def cell(value) -> str:
            return json.dumps(value, ensure_ascii=False)[:110]

        listing.set_rows(
            [
                {
                    "timestamp": str(item["timestamp"]),
                    "key": str(item["key"]),
                    "old": cell(item["old_value"]),
                    "new": cell(item["new_value"]),
                    "source": str(item["source"]),
                }
                for item in filtered
            ]
        )
        self.settings_history_status.configure(
            text=(
                f"{len(filtered)} entrée(s) affichée(s) sur {len(entries)} — "
                f"fichier : {settings_history.HISTORY_FILE.name}"
                + (
                    "  ·  Aucun changement enregistré pour le moment."
                    if not entries else ""
                )
            )
        )

    def _export_settings_history(self, kind: str) -> None:
        _all, filtered = self._settings_history_filtered()
        target = filedialog.asksaveasfilename(
            parent=self,
            title=f"Exporter l'historique des réglages ({kind.upper()})",
            defaultextension=f".{kind}",
            initialfile=f"the_golden_clean_reglages.{kind}",
            filetypes=((f"Fichiers {kind.upper()}", f"*.{kind}"), ("Tous les fichiers", "*.*")),
        )
        if not target:
            return
        ok, message = settings_history.export(filtered, target, kind)
        if ok:
            messagebox.showinfo("Export", message, parent=self)
        else:
            messagebox.showerror("Export", message, parent=self)

    # ==================================================================
    # 5.5.0 — Corbeille intégrée (Shell.Application, jamais suppression directe)
    # ==================================================================
    def _set_recycle_busy(self, busy: bool) -> None:
        self.recycle_busy = busy
        state = "disabled" if busy else "normal"
        for button in (
            getattr(self, "recycle_refresh_button", None),
            getattr(self, "recycle_restore_button", None),
            getattr(self, "recycle_empty_button", None),
        ):
            if self._alive_button(button):
                button.configure(state=state)

    def _refresh_recycle_ui(self) -> None:
        if self.recycle_busy:
            return
        if not self._alive(getattr(self, "recycle_status", None)):
            return
        self._set_recycle_busy(True)
        self.recycle_status.configure(text="Lecture réelle de la Corbeille…")

        def worker() -> None:
            items, error = recycle_bin.list_items()
            self.after(0, lambda: self._finish_recycle_list(items, error))

        threading.Thread(target=worker, daemon=True, name="TGC-RecycleList").start()

    def _finish_recycle_list(self, items: list[dict], error: str) -> None:
        self._set_recycle_busy(False)
        if not self._alive(getattr(self, "recycle_status", None)):
            return
        self.recycle_items = list(items)
        self.selected_recycle_index = None
        if error:
            self.recycle_list.set_rows([])
            self.recycle_status.configure(text=error)
            return
        summary = recycle_bin.summary(self.recycle_items)
        rows = []
        for item in self.recycle_items:
            size = (
                utils.format_size(item["size_bytes"])
                if isinstance(item["size_bytes"], int)
                else (item["size_text"] or "taille illisible")
            )
            rows.append(
                {
                    "name": item["name"],
                    "original": recycle_bin.display_path(item),
                    "size": size,
                    "deleted": item["deleted"] or "—",
                    "_index": item["index"],
                }
            )
        self.recycle_list.set_rows(rows)
        self.recycle_status.configure(
            text=(
                f"{summary['count']} élément(s)  ·  "
                f"{utils.format_size(summary['bytes'])} de tailles connues"
                + (
                    f"  ·  {summary['unknown_sizes']} taille(s) illisible(s)"
                    if summary["unknown_sizes"] else ""
                )
            )
        )

    def _restore_recycle_selected(self) -> None:
        if self.recycle_busy:
            return
        index = self.selected_recycle_index
        if index is None or not any(item["index"] == index for item in self.recycle_items):
            messagebox.showinfo("Corbeille", "Sélectionne un élément dans la liste.", parent=self)
            return
        self._set_recycle_busy(True)
        self.recycle_status.configure(text="Restauration en cours…")

        def worker() -> None:
            ok, message = recycle_bin.restore(index)
            self.after(0, lambda: self._finish_recycle_action(ok, message))

        threading.Thread(target=worker, daemon=True, name="TGC-RecycleRestore").start()

    def _finish_recycle_action(self, ok: bool, message: str) -> None:
        self._set_recycle_busy(False)
        if not self._alive(getattr(self, "recycle_status", None)):
            return
        self.recycle_status.configure(text=message)
        if ok:
            messagebox.showinfo("Corbeille", message, parent=self)
        else:
            messagebox.showwarning("Corbeille", message, parent=self)
        self.after(120, self._refresh_recycle_ui)

    def _empty_recycle_bin(self) -> None:
        if self.recycle_busy:
            return
        if not self.recycle_items:
            self._refresh_recycle_ui()
            self.recycle_status.configure(
                text="Liste actualisée : vérifie son contenu puis clique à nouveau pour vider."
            )
            return
        summary = recycle_bin.summary(self.recycle_items)
        detail = (
            f"{summary['count']} élément(s) réellement listé(s), "
            f"{utils.format_size(summary['bytes'])} de tailles connues."
        )
        if not messagebox.askyesno(
            "Vider la Corbeille",
            f"{detail}\n\nCette action vide toute la Corbeille Windows "
            "(Clear-RecycleBin -Force) et n'est pas réversible.\nContinuer ?",
            parent=self,
        ):
            log("Corbeille : vidage annulé par l'utilisateur.")
            return
        self._set_recycle_busy(True)
        self.recycle_status.configure(text="Vidage de la Corbeille en cours…")

        def worker() -> None:
            ok, message = recycle_bin.empty()
            self.after(0, lambda: self._finish_recycle_action(ok, message))

        threading.Thread(target=worker, daemon=True, name="TGC-RecycleEmpty").start()

    # ==================================================================
    # 5.5.0 — carte thermique bornée (lecture seule)
    # ==================================================================
    def _heat_set_busy(self, busy: bool) -> None:
        self.heat_busy = busy
        for button in (
            getattr(self, "heat_start_button", None),
            getattr(self, "heat_stop_button", None),
        ):
            if self._alive_button(button):
                button.configure(state="disabled" if busy else "normal")
        if busy and self._alive(getattr(self, "heat_stop_button", None)):
            self.heat_stop_button.configure(state="normal")

    def _heat_analyze(self) -> None:
        if self.heat_busy:
            return
        root = str(self.heat_root_var.get() or "").strip()
        if not root:
            messagebox.showinfo("Carte thermique", "Indique un dossier racine.", parent=self)
            return
        cancel = threading.Event()
        self.heat_cancel = cancel
        self._heat_set_busy(True)
        self.heat_progress.set(0)
        self.heat_status.configure(text="Mesure des tailles réelles…")

        def progress(done: int, _total: int, message: str) -> None:
            self.after(0, lambda: self._heat_progress(done, message))

        def worker() -> None:
            try:
                result = storage.collect_folder_tree(
                    root, cancel_event=cancel, progress=progress
                )
            except Exception as exc:
                result = {
                    "root": root, "folders": [], "bytes": 0, "files": 0,
                    "truncated": False, "cancelled": False, "error": str(exc),
                }
            self.after(0, lambda: self._heat_done(result))

        threading.Thread(target=worker, daemon=True, name="TGC-Heatmap").start()

    def _heat_progress(self, done: int, message: str) -> None:
        if not self._alive(getattr(self, "heat_status", None)):
            return
        self.heat_status.configure(text=f"{done} fichier(s) mesuré(s)  ·  {message}")

    def _heat_cancel(self) -> None:
        if self.heat_cancel is not None:
            self.heat_cancel.set()
        if self._alive(getattr(self, "heat_status", None)):
            self.heat_status.configure(text="Annulation demandée…")

    def _heat_done(self, result: dict) -> None:
        self._heat_set_busy(False)
        if not self._alive(getattr(self, "heat_status", None)):
            return
        folders = result.get("folders") if isinstance(result.get("folders"), list) else []
        total = result.get("bytes", 0) if isinstance(result.get("bytes"), int) else 0
        files = result.get("files", 0) if isinstance(result.get("files"), int) else 0
        self.heatmap.set_folders(
            folders, total, bool(result.get("truncated")), str(result.get("root", ""))
        )
        status = (
            f"{len(folders)} dossier(s)  ·  {utils.format_size(total)} mesurés  ·  "
            f"{files} fichier(s)"
        )
        if result.get("truncated"):
            status += "  ·  LIMITE ATTEINTE : total partiel, non estimé."
        if result.get("cancelled"):
            status += "  ·  Analyse annulée."
        if result.get("error"):
            status = f"Analyse impossible : {result['error']}"
        self.heat_status.configure(text=status)
        self.heat_progress.set(1 if not result.get("cancelled") else 0)

    # ==================================================================
    # Statistiques 30 jours (données réelles de clean_history.json)
    # ==================================================================
    def _build_statistics(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        header.pack(fill="x", padx=24, pady=(24, 12))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="STATISTIQUES — 30 DERNIERS JOURS", font=FONT_H2,
            text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))
        ctk.CTkButton(
            header, text="ACTUALISER", font=FONT_SMALL, height=30,
            fg_color=COLORS["panel_light"], hover_color=COLORS["border"],
            text_color=COLORS["text"], command=self._refresh_statistics,
        ).grid(row=0, column=1, sticky="e", padx=20, pady=(16, 4))
        ctk.CTkLabel(
            header,
            text=(
                "Lecture de %APPDATA%\\The Golden Clean\\clean_history.json — "
                "aucune valeur estimée ni inventée."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify="left", anchor="w",
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=20, pady=(0, 14))

        kpis = ctk.CTkFrame(scroll, fg_color="transparent")
        kpis.pack(fill="x", padx=24, pady=(0, 12))
        kpis.grid_columnconfigure((0, 1, 2), weight=1)
        self.stat_total_label = self._stat_kpi(kpis, "TOTAL LIBÉRÉ / 30 J", 0)
        self.stat_operations_label = self._stat_kpi(kpis, "OPÉRATIONS", 1)
        self.stat_days_label = self._stat_kpi(kpis, "JOURS ACTIFS", 2)

        self.stats_empty_label = ctk.CTkLabel(
            scroll, text="Aucun nettoyage sur les 30 derniers jours",
            font=FONT_H2, text_color=COLORS["text_muted"], anchor="w",
        )

        data = ctk.CTkFrame(scroll, fg_color="transparent")
        data.grid_columnconfigure(0, weight=1)
        self.stats_data_frame = data

        chart_card = ctk.CTkFrame(
            data, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        chart_card.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            chart_card, text="CUMUL QUOTIDIEN", font=FONT_H3,
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=18, pady=(14, 6))
        self.stats_chart = FreedChart(
            chart_card, height=120, max_points=config.STATS_DAYS,
            title="30 JOURS / CUMUL RÉEL",
            empty_text="Aucun nettoyage sur les 30 derniers jours",
        )
        self.stats_chart.pack(fill="x", padx=16, pady=(0, 16))

        # 5.3.0 — camembert réel : parts et pourcentages calculés depuis
        # clean_history.json, catégorie déduite de "tache:<id>" (même resolver
        # que les statistiques 30 jours).
        donut_card = ctk.CTkFrame(
            data, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        donut_card.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        donut_card.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkLabel(
            donut_card, text=tr("OCTETS LIBÉRÉS PAR CATÉGORIE"), font=FONT_H3,
            text_color=COLORS["text"], anchor=rtl_anchor(),
        ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=18, pady=(14, 6))
        self.stat_donut = FreedDonut(
            donut_card, height=190,
            empty_text=tr("Aucun nettoyage pour le moment"),
        )
        self.stat_donut.grid(row=1, column=0, sticky="nsew", padx=(16, 8), pady=(0, 16))
        legend = ctk.CTkScrollableFrame(
            donut_card, height=190, fg_color="transparent"
        )
        legend.grid(row=1, column=1, sticky="nsew", padx=(8, 16), pady=(0, 16))
        legend.grid_columnconfigure((0, 1, 2), weight=1)
        for column, label in enumerate(("CATÉGORIE", "LIBÉRÉ", "%")):
            ctk.CTkLabel(
                legend, text=label, font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor=rtl_anchor(),
            ).grid(row=0, column=column, sticky="ew", padx=4, pady=(0, 4))
        self.stat_donut_legend = legend
        self.stat_donut_note = ctk.CTkLabel(
            donut_card, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(),
            justify=rtl_justify(),
        )
        self.stat_donut_note.grid(
            row=2, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 12)
        )

        # 5.5.0 — répartition horaire réelle (24 buckets 0-23) depuis les
        # horodatages de clean_history.json ; aucun chiffre n'est fabriqué.
        hour_card = ctk.CTkFrame(
            data, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        hour_card.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        ctk.CTkLabel(
            hour_card, text="RÉPARTITION HORAIRE (24 H)", font=FONT_H3,
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=18, pady=(14, 4))
        self.stat_hourly = HourlyBars(
            hour_card, height=150,
            empty_text="Aucun nettoyage enregistré : les 24 heures restent à zéro.",
        )
        self.stat_hourly.pack(fill="x", padx=16, pady=(0, 14))

        day_card = ctk.CTkFrame(
            data, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        day_card.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        ctk.CTkLabel(
            day_card, text="RÉPARTITION PAR JOUR", font=FONT_H3,
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=18, pady=(14, 6))
        self.stat_day_list = ModernList(
            day_card,
            columns=[
                {"key": "date", "label": "JOUR", "width": 120, "font": FONT_SMALL},
                {"key": "operations", "label": "OPÉRATIONS", "width": 110, "font": FONT_SMALL},
                {"key": "freed", "label": "LIBÉRÉ (RÉEL)", "font": FONT_SMALL},
            ],
            row_height=28, height=170,
        )
        self.stat_day_list.pack(fill="x", padx=10, pady=(0, 12))

        cat_card = ctk.CTkFrame(
            data, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        cat_card.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        ctk.CTkLabel(
            cat_card, text="RÉPARTITION PAR CATÉGORIE", font=FONT_H3,
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=18, pady=(14, 4))
        self.stat_category_note = ctk.CTkLabel(
            cat_card, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.stat_category_note.pack(fill="x", padx=18)
        self.stat_category_list = ModernList(
            cat_card,
            columns=[
                {"key": "category", "label": "CATÉGORIE", "width": 180, "font": FONT_SMALL},
                {"key": "operations", "label": "OPÉRATIONS", "width": 110, "font": FONT_SMALL},
                {"key": "freed", "label": "LIBÉRÉ (RÉEL)", "font": FONT_SMALL},
            ],
            row_height=28, height=150,
        )
        self.stat_category_list.pack(fill="x", padx=10, pady=(6, 12))

        self._refresh_statistics()

    def _stat_kpi(self, parent: ctk.CTkFrame, title: str, column: int) -> ctk.CTkLabel:
        card = ctk.CTkFrame(
            parent, fg_color=COLORS["panel"], corner_radius=16,
            border_width=1, border_color=COLORS["border"],
        )
        card.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 10, 0))
        ctk.CTkLabel(
            card, text=title, font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 2))
        value = ctk.CTkLabel(
            card, text="—", font=FONT_H2, text_color=COLORS["accent"], anchor="w"
        )
        value.pack(fill="x", padx=16, pady=(0, 16))
        return value

    def _refresh_statistics(self) -> None:
        """Recharge l'historique réel (verrou interne) et met à jour le panneau."""
        if not self._alive(getattr(self, "stats_chart", None)):
            return
        categories = {task.id: task.category for task in cleaner.get_tasks()}

        def resolver(source):
            text = str(source or "")
            if text.startswith("tache:"):
                return categories.get(text.split(":", 1)[1])
            return None  # opération groupée : catégorie non attribuable

        stats = clean_history.stats_30_days(
            days=config.STATS_DAYS, category_resolver=resolver
        )
        self.stat_total_label.configure(text=utils.format_size(stats["total_freed"]))
        self.stat_operations_label.configure(text=str(stats["operations"]))
        self.stat_days_label.configure(text=str(stats["active_days"]))

        # Le camembert lit TOUT l'historique (pas seulement 30 jours) ; les
        # cartes 30 jours gardent leur propre fenêtre et leurs états vides.
        self.stats_empty_label.pack_forget()
        self.stats_data_frame.pack(fill="x", padx=24, pady=(0, 24))
        max_points = config.PERF_CHART_POINTS if self.performance_mode else config.STATS_DAYS
        self.stats_chart.max_points = max_points
        self.stats_chart.set_points(stats["points"][-max_points:])
        self.stat_day_list.set_rows(
            [
                {
                    "date": item["date"],
                    "operations": str(item["operations"]),
                    "freed": utils.format_size(item["freed_bytes"]),
                }
                for item in stats["by_day"]
            ]
        )
        self.stat_category_note.configure(
            text=(
                "Catégories déduites des tâches enregistrées. "
                "Les opérations groupées ne sont pas ventilées."
                if stats["by_category"]
                else "Aucune catégorie attribuable : seules les opérations "
                     "groupées ont été enregistrées."
            )
        )
        self.stat_category_list.set_rows(
            [
                {
                    "category": item["category"],
                    "operations": str(item["operations"]),
                    "freed": utils.format_size(item["freed_bytes"]),
                }
                for item in stats["by_category"]
            ]
        )
        hourly = clean_history.hourly_distribution()
        if self._alive(getattr(self, "stat_hourly", None)):
            self.stat_hourly.set_distribution(hourly)
        self._refresh_donut(resolver)

    def _refresh_donut(self, resolver) -> None:
        """Camembert et légende : uniquement des données réelles d'historique."""
        donut = getattr(self, "stat_donut", None)
        if not self._alive(donut):
            return
        breakdown = clean_history.category_breakdown(resolver)
        roles = ("accent", "green", "info", "purple", "orange", "pink", "danger", "warning")
        slices: list[dict] = []
        for index, item in enumerate(breakdown["categories"]):
            role = CATEGORY_ROLES.get(item["category"], roles[index % len(roles)])
            slices.append(
                {
                    "category": item["category"],
                    "freed_bytes": item["freed_bytes"],
                    "percent": item["percent"],
                    "color": COLORS.get(role, COLORS["accent"]),
                }
            )
        # Le centre affiche la somme des parts attribuées (dénominateur des %).
        donut.set_slices(slices, breakdown["attributed_freed"])
        if breakdown["operations"] == 0:
            donut.empty_label.configure(text=tr("Aucun nettoyage pour le moment"))
        elif not slices:
            donut.empty_label.configure(
                text="Aucune catégorie attribuable : seules les opérations "
                     "groupées ont été enregistrées."
            )

        legend = self.stat_donut_legend
        for child in list(legend.winfo_children()):
            if getattr(child, "_tgc_dynamic", False):
                child.destroy()
        for row, item in enumerate(slices, start=1):
            for column, value in enumerate(
                (
                    item["category"],
                    utils.format_size(item["freed_bytes"]),
                    f"{item['percent']:g} %",
                )
            ):
                label = ctk.CTkLabel(
                    legend, text=value, font=FONT_SMALL,
                    text_color=COLORS["text"] if column == 0 else COLORS["text_muted"],
                    anchor=rtl_anchor(),
                )
                label._tgc_dynamic = True  # type: ignore[attr-defined]
                label.grid(row=row, column=column, sticky="ew", padx=4, pady=1)
        unattributed = breakdown["unattributed_freed"]
        self.stat_donut_note.configure(
            text=(
                "Les opérations groupées ("
                f"{utils.format_size(unattributed)}) ne sont pas ventilées."
                if unattributed > 0 else ""
            )
        )

    # ------------------------------------------------------------------
    # 5.4.0 — comparateur de dossiers (lecture seule, annulable, borné)
    # ------------------------------------------------------------------
    def _choose_compare_folder(self, side: str) -> None:
        folder = filedialog.askdirectory(
            parent=self, title="Choisir le dossier " + ("gauche" if side == "left" else "droit")
        )
        if not folder:
            return
        candidate = Path(folder)
        if not folder_compare.is_allowed_root(candidate):
            messagebox.showerror(
                "Dossier refusé",
                "Seuls les dossiers de ton profil et les lecteurs amovibles sûrs "
                "sont autorisés (jamais System32, Windows ou les outils de sécurité).",
                parent=self,
            )
            return
        (self.compare_left_var if side == "left" else self.compare_right_var).set(str(candidate))
        self.compare_status.configure(text=f"Dossier {side} : {candidate}")

    def _start_compare(self) -> None:
        if self.compare_running:
            messagebox.showinfo("Comparateur", "Une comparaison est déjà en cours.", parent=self)
            return
        left, right = self.compare_left_var.get().strip(), self.compare_right_var.get().strip()
        if not left or not right:
            messagebox.showinfo(
                "Comparateur", "Choisis les deux dossiers à comparer.", parent=self
            )
            return
        for path in (left, right):
            if not folder_compare.is_allowed_root(Path(path)):
                messagebox.showerror("Dossier refusé", f"Emplacement non autorisé :\n{path}", parent=self)
                return
        event = threading.Event()
        self.compare_cancel = event
        self.compare_running = True
        self.compare_start_button.configure(state="disabled")
        self.compare_stop_button.configure(state="normal")
        self.compare_status.configure(text="COMPARAISON EN COURS — lecture seule…")
        self.compare_progress.set(0)
        for box in self.compare_boxes.values():
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.configure(state="disabled")
        threading.Thread(
            target=self._compare_worker, args=(left, right, event),
            daemon=True, name="tgc-compare",
        ).start()

    def _compare_worker(self, left: str, right: str, event: threading.Event) -> None:
        def progress(done: int, total: int, message: str) -> None:
            if event.is_set():
                return
            self.after(
                0,
                lambda: (
                    self.compare_progress.set(min(1.0, max(0.0, done / max(1, total)))),
                    self.compare_status.configure(
                        text=f"{message} — {done}/{total}"
                    ),
                ),
            )

        try:
            result = folder_compare.compare_folders(left, right, event, progress)
            error = None
        except Exception as exc:
            result, error = None, str(exc)
            log(f"Comparateur : erreur ({exc})", "WARNING")
        self.after(0, lambda: self._finish_compare(result, error, event.is_set()))

    def _cancel_compare(self) -> None:
        if self.compare_running and self.compare_cancel is not None:
            self.compare_cancel.set()
            self.compare_status.configure(text="ANNULATION EN COURS…")

    def _finish_compare(self, result: dict | None, error: str | None, cancelled: bool) -> None:
        self.compare_running = False
        self.compare_cancel = None
        self._alive_button(self.compare_start_button, state="normal")
        self._alive_button(self.compare_stop_button, state="disabled")
        if error:
            self.compare_status.configure(text=f"ÉCHEC — {error}")
            return
        if not result:
            return
        self.compare_result = result
        for key, box in self.compare_boxes.items():
            rows = result.get(key) or []
            text = "\n".join(
                f"{row.get('path', '')}  ·  {row.get('size', '')}  ·  {row.get('modified', '')}"
                + (f"  ·  {row.get('detail', '')}" if row.get("detail") else "")
                for row in rows
            ) or "Aucun élément."
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("1.0", text)
            box.configure(state="disabled")
        self.compare_progress.set(1.0 if not cancelled else 0.0)
        skipped = len(result.get("skipped") or [])
        self.compare_status.configure(
            text=(
                f"{'ANNULÉ' if cancelled else 'TERMINÉ'} — "
                f"{len(result['left_only'])} gauche, {len(result['right_only'])} droite, "
                f"{len(result['different'])} différents, {len(result['identical'])} identiques"
                + (f", {skipped} ignoré(s)" if skipped else "")
                + "  ·  lecture seule, aucune suppression."
            )
        )

    @staticmethod
    def _alive_button(button, **kwargs) -> None:
        try:
            if button is not None and bool(button.winfo_exists()):
                button.configure(**kwargs)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Doublons (lecture seule, suppression par la Corbeille uniquement)
    # ------------------------------------------------------------------
    def _scan_duplicates(self) -> None:
        """Lance un scan annulable : hash SHA-256 OU similarité de nom."""
        if self.duplicate_scanning:
            messagebox.showinfo("Doublons", "Une analyse est déjà en cours.", parent=self)
            return
        mode = self.duplicate_mode.get()
        event = threading.Event()
        self.duplicate_cancel = event
        self.duplicate_scanning = True
        self._scan_mode = mode
        self.duplicate_stop_button.configure(state="normal")
        self.duplicate_progress.set(0)
        self.duplicate_status.configure(
            text=(
                "ANALYSE EN COURS — similarité des noms (lecture seule)…"
                if mode == "fuzzy"
                else "ANALYSE EN COURS — taille puis SHA-256 (lecture seule)…"
            )
        )
        threading.Thread(
            target=self._duplicate_worker, args=(event, mode),
            daemon=True, name="tgc-duplicates",
        ).start()

    def _duplicate_worker(self, event: threading.Event, mode: str) -> None:
        def progress(done: int, total: int, message: str) -> None:
            if event.is_set():
                return
            now = time.monotonic()
            if now - self._dup_progress_last < 0.12:
                return
            self._dup_progress_last = now
            self.after(
                0,
                lambda: (
                    self.duplicate_progress.set(min(1.0, max(0.0, done / max(1, total)))),
                    self.duplicate_status.configure(
                        text=f"{message} — {done}/{total} (annulable)"
                    ),
                ),
            )

        try:
            if mode == "fuzzy":
                try:
                    threshold = float(self.duplicate_threshold.get())
                except ValueError:
                    threshold = duplicates.DEFAULT_FUZZY_SCORE
                groups = duplicates.scan_fuzzy_duplicates(
                    min_score=threshold, max_groups=40,
                    cancel_event=event, progress=progress,
                )
            else:
                groups = duplicates.scan_duplicates(max_groups=40, cancel_event=event)
            error = None
        except Exception as exc:
            groups, error = [], str(exc)
            log(f"Scan doublons : erreur ({exc})", "WARNING")
        self.after(
            0, lambda: self._finish_duplicate_scan(groups, error, event.is_set(), mode)
        )

    def _duplicate_progress(self, done: int, total: int, message: str) -> None:
        if self._alive(getattr(self, "duplicate_progress", None)):
            self.duplicate_progress.set(min(1.0, max(0.0, done / max(1, total))))
        if self._alive(getattr(self, "duplicate_status", None)):
            self.duplicate_status.configure(text=f"{message} — {done}/{total}")

    def _cancel_duplicate_scan(self) -> None:
        if self.duplicate_scanning and self.duplicate_cancel is not None:
            self.duplicate_cancel.set()
            self.duplicate_status.configure(text="ANNULATION EN COURS…")

    def _finish_duplicate_scan(
        self, groups: list[dict], error: str | None, cancelled: bool,
        mode: str | None = None,
    ) -> None:
        mode = mode or getattr(self, "_scan_mode", "hash")
        self.duplicate_scanning = False
        self.duplicate_cancel = None
        self.duplicate_stop_button.configure(state="disabled")
        # Les deux modes coexistent : un nouveau scan ne remplace que ses
        # propres groupes, jamais ceux de l'autre mode.
        kept = [
            group for group in self.duplicate_groups
            if str(group.get("mode", "hash")) != mode
        ]
        self.duplicate_groups = kept + list(groups or [])
        self.selected_duplicate = None
        self._render_duplicate_rows()
        self._refresh_filtered_files()
        self._flush_pending_rebuild()
        self.duplicate_progress.set(1.0 if not cancelled else 0.0)
        same_mode = [
            group for group in self.duplicate_groups
            if str(group.get("mode", "hash")) == mode
        ]
        if error:
            self.duplicate_status.configure(text=f"ÉCHEC — {error}")
        elif cancelled:
            self.duplicate_status.configure(
                text=f"ANALYSE ANNULÉE — {len(same_mode)} groupe(s) partiel(s) en mode {mode}."
            )
        else:
            wasted = sum(
                max(group.get("sizes", {}).values(), default=group.get("size", 0))
                * (group.get("count", 1) - 1)
                for group in same_mode
            )
            label = "noms proches" if mode == "fuzzy" else "SHA-256"
            self.duplicate_status.configure(
                text=(
                    f"TERMINÉ — {len(same_mode)} groupe(s) {label}, "
                    f"{utils.format_size(wasted)} récupérables (corbeille seulement). "
                    "Aucune case cochée automatiquement."
                )
            )
            self._sound(sound.SOUND_SCAN)

    def _render_duplicate_rows(self) -> None:
        # Les filtres ne recalculent rien : ils ne font que masquer des groupes
        # déjà obtenus par les scans (SHA-256 et/ou similarité de nom).
        groups, _visible, _total = file_filters.filter_duplicate_groups(
            self.duplicate_groups, self.file_filter
        )
        self.duplicate_filtered = groups
        rows = []
        for index, group in enumerate(groups):
            paths = group.get("paths") or []
            mode = str(group.get("mode", "hash"))
            score = group.get("score")
            score_text = (
                f"FLOU {float(score) * 100:.0f} %" if mode == "fuzzy" and score is not None
                else "HASH 100 %"
            )
            rows.append(
                {
                    "score": score_text,
                    "hash": (str(group.get("hash", ""))[:16] + "…") if mode == "hash" else "—",
                    "size": utils.format_size(
                        max(group.get("sizes", {}).values(), default=group.get("size", 0))
                    ),
                    "count": str(group.get("count", len(paths))),
                    "path": str(paths[0]) if paths else "—",
                    "_index": index,
                    "color": COLORS["green"],
                }
            )
        self.duplicate_list.set_rows(rows)
        count_label = getattr(self, "duplicate_count_label", None)
        if self._alive(count_label):
            count_label.configure(
                text=(
                    f"Groupes affichés : {len(groups)} / {len(self.duplicate_groups)}"
                    + ("" if groups else "  ·  état vide : aucun groupe ne correspond aux filtres.")
                )
            )

    def _on_duplicate_select(self, row: dict) -> None:
        index = row.get("_index")
        self.selected_duplicate = index if isinstance(index, int) else None

    def _recycle_duplicates(self) -> None:
        """Ouvre une sélection sans aucune case cochée, puis un résumé exact."""
        index = self.selected_duplicate
        if index is None or not 0 <= index < len(self.duplicate_filtered):
            messagebox.showinfo(
                "Doublons", tr("Sélectionne un élément dans la liste."), parent=self
            )
            return
        shown = self.duplicate_filtered[index]
        source_index = int(shown.get("_source_index", -1))
        if not 0 <= source_index < len(self.duplicate_groups):
            return
        group = self.duplicate_groups[source_index]
        paths = list(shown.get("paths") or [])
        if len(paths) < 2:
            return

        dialog = ctk.CTkToplevel(self)
        dialog.title("Choisir les fichiers à envoyer à la corbeille")
        dialog.transient(self)
        dialog.geometry("760x460")
        dialog.resizable(False, False)
        dialog.grid_columnconfigure(0, weight=1)
        dialog.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            dialog,
            text=(
                "Aucune case n'est cochée automatiquement. Coche les fichiers à "
                "envoyer à la Corbeille ; garde au moins une copie."
            ),
            font=FONT_BODY, text_color=COLORS["text"],
            anchor=rtl_anchor(), justify=rtl_justify(), wraplength=700,
        ).grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 8))
        scroll = ctk.CTkScrollableFrame(dialog, fg_color=COLORS["panel"])
        scroll.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 8))
        scroll.grid_columnconfigure(0, weight=1)
        checks: dict[str, ctk.BooleanVar] = {}
        sizes = group.get("sizes") if isinstance(group.get("sizes"), dict) else {}
        for row_index, path in enumerate(paths):
            variable = ctk.BooleanVar(value=False)  # jamais coché automatiquement
            checks[path] = variable
            size = utils.format_size(sizes.get(path, group.get("size", 0)))
            ctk.CTkCheckBox(
                scroll,
                text=f"{Path(path).name}  ·  {size}\n{path}",
                variable=variable, font=FONT_SMALL,
                checkbox_width=16, checkbox_height=16,
                fg_color=COLORS["danger"], hover_color=tint(COLORS["danger"], 0.7),
                anchor=rtl_anchor(), justify=rtl_justify(),
            ).grid(row=row_index, column=0, sticky="ew", padx=10, pady=4)
        actions = ctk.CTkFrame(dialog, fg_color="transparent")
        actions.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 14))

        def confirm() -> None:
            selected = [path for path, variable in checks.items() if variable.get()]
            if not selected:
                messagebox.showinfo(
                    "Doublons", tr("Sélectionne au moins un fichier."), parent=dialog
                )
                return
            if len(selected) >= len(paths):
                messagebox.showwarning(
                    "Doublons", "Garde au moins une copie (décoche un fichier).", parent=dialog
                )
                return
            dialog.destroy()
            self._verify_and_recycle(group, source_index, paths, selected)

        ctk.CTkButton(
            actions, text="→ CORBEILLE (SÉLECTION)", height=34, font=FONT_SMALL,
            fg_color=tint(COLORS["danger"], 0.18), border_width=1,
            border_color=tint(COLORS["danger"], 0.45), text_color=COLORS["danger"],
            anchor=rtl_anchor(), command=confirm,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text="ANNULER", height=34, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            anchor=rtl_anchor(), command=dialog.destroy,
        ).pack(side="left")

    def _verify_and_recycle(
        self, group: dict, source_index: int, paths: list[str], selected: list[str]
    ) -> None:
        """Revérifie tout, affiche le résumé exact, puis utilise la Corbeille."""
        mode = str(group.get("mode", "hash"))
        sizes = group.get("sizes") if isinstance(group.get("sizes"), dict) else {}
        expected_hash = str(group.get("hash", "")).lower()
        kept = [path for path in paths if path not in selected]

        for path in paths:
            if not duplicates.is_public_path(path):
                messagebox.showerror(
                    "Sécurité", f"Chemin hors des dossiers publics autorisés :\n{path}",
                    parent=self,
                )
                return
            try:
                actual = Path(path).stat().st_size
                expected = int(sizes.get(path, group.get("size", 0)))
            except (OSError, TypeError, ValueError):
                messagebox.showerror(
                    "Sécurité", f"Fichier inaccessible depuis l'analyse :\n{path}", parent=self
                )
                return
            if actual != expected:
                messagebox.showerror(
                    "Sécurité", f"Taille modifiée depuis l'analyse :\n{path}", parent=self
                )
                return
            if mode == "hash" and duplicates.hash_file(path) != expected_hash:
                messagebox.showerror(
                    "Sécurité", f"Empreinte modifiée depuis l'analyse :\n{path}", parent=self
                )
                return
            if mode == "fuzzy":
                score = duplicates.name_similarity(Path(kept[0]).name, Path(path).name)
                if score + 0.001 < float(group.get("score", 0)):
                    messagebox.showerror(
                        "Sécurité", f"Nom modifié depuis l'analyse :\n{path}", parent=self
                    )
                    return

        listing = "\n".join(
            f"  • {path}  ({utils.format_size(sizes.get(path, group.get('size', 0)))})"
            for path in selected
        )
        total = sum(int(sizes.get(path, group.get("size", 0))) for path in selected)
        header = (
            f"Groupe SHA-256 {expected_hash[:16]}…\n\n"
            if mode == "hash"
            else f"Groupe noms proches — similarité {float(group.get('score', 0)) * 100:.0f} %\n\n"
        )
        if not messagebox.askyesno(
            "Corbeille — doublons",
            header
            + f"Conservé(s) : {', '.join(Path(p).name for p in kept)}\n\n"
            + f"À envoyer à la corbeille ({len(selected)} fichier(s), "
            + f"{utils.format_size(total)}) :\n{listing}\n\n"
            + "Aucune suppression définitive.",
            parent=self,
        ):
            log("Doublons : suppression annulée après résumé.")
            return

        results: list[tuple[bool, str, str]] = []
        for path in selected:
            ok, message = storage.send_to_recycle_bin(path)
            results.append((ok, path, message))
            log(f"Doublon ({mode}) → corbeille : {path} — {message}")
        failures = [item for item in results if not item[0]]
        if failures:
            messagebox.showerror(
                "Corbeille — doublons",
                f"{len(failures)} échec(s) sur {len(results)} :\n"
                + "\n".join(f"  • {path} — {msg}" for _ok, path, msg in failures),
                parent=self,
            )
        else:
            messagebox.showinfo(
                "Corbeille — doublons",
                f"{len(results)} fichier(s) envoyés à la corbeille "
                f"({utils.format_size(total)} récupérables).",
                parent=self,
            )
        sent = {item[1] for item in results if item[0]}
        remaining = [item for item in (group.get("paths") or []) if item not in sent]
        if len(remaining) >= 2:
            group["paths"] = remaining
            group["count"] = len(remaining)
            for path in sent:
                group.get("sizes", {}).pop(path, None)
        elif 0 <= source_index < len(self.duplicate_groups):
            self.duplicate_groups.pop(source_index)
        self.selected_duplicate = None
        self._render_duplicate_rows()
        self._refresh_filtered_files()
        self.duplicate_status.configure(
            text=f"{len(self.duplicate_groups)} groupe(s) restant(s) après envoi à la corbeille."
        )

    # ------------------------------------------------------------------
    # Export du journal
    # ------------------------------------------------------------------
    def _export_log_txt(self) -> None:
        target = filedialog.asksaveasfilename(
            parent=self,
            title="Exporter le journal (TXT)",
            defaultextension=".txt",
            initialfile="the_golden_clean_journal.txt",
            filetypes=(("Fichiers texte", "*.txt"), ("Tous les fichiers", "*.*")),
        )
        if not target:
            return
        try:
            source = config.LOG_FILE.read_text(encoding="utf-8", errors="replace")
            Path(target).write_text(source, encoding="utf-8")
            log("Journal exporté avec succès (TXT).")
        except Exception as exc:
            messagebox.showerror("Export", f"Impossible d'exporter le journal : {exc}", parent=self)

    def _export_log_json(self) -> None:
        target = filedialog.asksaveasfilename(
            parent=self,
            title="Exporter le journal (JSON)",
            defaultextension=".json",
            initialfile="the_golden_clean_journal.json",
            filetypes=(("Fichiers JSON", "*.json"), ("Tous les fichiers", "*.*")),
        )
        if target:
            self._write_log_export(target, "json")

    def _export_log_csv(self) -> None:
        target = filedialog.asksaveasfilename(
            parent=self,
            title="Exporter le journal (CSV)",
            defaultextension=".csv",
            initialfile="the_golden_clean_journal.csv",
            filetypes=(("Fichiers CSV", "*.csv"), ("Tous les fichiers", "*.*")),
        )
        if target:
            self._write_log_export(target, "csv")

    def _write_log_export(self, target: str, kind: str) -> None:
        try:
            source = (
                config.LOG_FILE.read_text(encoding="utf-8", errors="replace")
                if config.LOG_FILE.exists()
                else ""
            )
            entries = _parse_log_entries(source)
            if kind == "json":
                Path(target).write_text(
                    json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            else:
                with open(target, "w", encoding="utf-8-sig", newline="") as handle:
                    writer = csv.writer(handle, delimiter=";")
                    writer.writerow(("horodatage", "action", "detail"))
                    for entry in entries:
                        writer.writerow(
                            (entry["horodatage"], entry["action"], entry["detail"])
                        )
            log(f"Journal exporté avec succès ({kind.upper()}) : {len(entries)} entrées.")
            messagebox.showinfo(
                "Export", f"{len(entries)} entrées exportées en {kind.upper()}.",
                parent=self,
            )
        except Exception as exc:
            messagebox.showerror("Export", f"Impossible d'exporter le journal : {exc}", parent=self)

    def _build_log(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(3, weight=1)
        toolbar = ctk.CTkFrame(parent, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkButton(
            toolbar, text=tr("ACTUALISER"), height=32, font=FONT_SMALL,
            anchor=rtl_anchor(), fg_color=COLORS["panel_light"],
            command=self._refresh_log,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            toolbar, text=tr("OUVRIR LE DOSSIER"), height=32, font=FONT_SMALL,
            fg_color=COLORS["panel_light"],
            command=lambda: utils.open_in_explorer(config.APP_DATA),
        ).pack(side="left")
        self.log_count_label = ctk.CTkLabel(
            toolbar, text="", font=FONT_SMALL, text_color=COLORS["text_muted"], anchor="e"
        )
        self.log_count_label.pack(side="right")

        filters = ctk.CTkFrame(parent, fg_color="transparent")
        filters.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.log_search_var = ctk.StringVar(value="")
        search = ctk.CTkEntry(
            filters, textvariable=self.log_search_var, height=32, width=270,
            font=FONT_SMALL, placeholder_text="Rechercher dans le journal…",
        )
        search.pack(side="left", padx=(0, 6))
        search.bind("<KeyRelease>", self._on_log_filter_change)
        self.log_start_var = ctk.StringVar(value="")
        start = ctk.CTkEntry(
            filters, textvariable=self.log_start_var, height=32, width=140,
            font=FONT_SMALL, placeholder_text="DU (AAAA-MM-JJ)",
        )
        start.pack(side="left", padx=(0, 6))
        start.bind("<KeyRelease>", self._on_log_filter_change)
        self.log_end_var = ctk.StringVar(value="")
        end = ctk.CTkEntry(
            filters, textvariable=self.log_end_var, height=32, width=140,
            font=FONT_SMALL, placeholder_text="AU (AAAA-MM-JJ)",
        )
        end.pack(side="left", padx=(0, 6))
        end.bind("<KeyRelease>", self._on_log_filter_change)
        self.log_category_var = ctk.StringVar(value="TOUTES")
        self.log_category_combo = ctk.CTkComboBox(
            filters, variable=self.log_category_var, values=["TOUTES"],
            state="readonly", height=32, width=130, font=FONT_SMALL,
            command=self._on_log_filter_change,
        )
        self.log_category_combo.pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            filters, text=tr("TOUT AFFICHER"), height=32, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._clear_log_filters,
        ).pack(side="right")

        # 5.3.0 — calendrier du journal : mois navigable, données réelles
        # (horodatages de clean_history.json et lignes du journal local).
        today = datetime.now()
        self.calendar_year, self.calendar_month = today.year, today.month
        self.calendar_selected_day: int | None = None
        cal = ctk.CTkFrame(
            parent, fg_color=COLORS["panel"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        cal.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        for column in range(7):
            cal.grid_columnconfigure(column, weight=1, uniform="tgc-calendar")
        cal_header = ctk.CTkFrame(cal, fg_color="transparent")
        cal_header.grid(row=0, column=0, columnspan=7, sticky="ew", padx=12, pady=(10, 4))
        self.calendar_month_label = ctk.CTkLabel(
            cal_header, text="", font=FONT_H3, text_color=COLORS["text"],
            anchor=rtl_anchor(),
        )
        self.calendar_month_label.pack(side="left")
        self.calendar_total_label = ctk.CTkLabel(
            cal_header, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(),
        )
        self.calendar_total_label.pack(side="left", padx=(12, 0))
        for label, command in (
            ("◀", lambda: self._calendar_shift(-1)),
            (tr("MOIS COURANT"), self._calendar_today),
            ("▶", lambda: self._calendar_shift(1)),
        ):
            ctk.CTkButton(
                cal_header, text=label, width=40 if label in ("◀", "▶") else 110,
                height=26, font=FONT_SMALL,
                fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["text"],
                command=command,
            ).pack(side="right", padx=(4, 0))
        for column, weekday in enumerate(("LUN", "MAR", "MER", "JEU", "VEN", "SAM", "DIM")):
            ctk.CTkLabel(
                cal, text=weekday, font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="center",
            ).grid(row=1, column=column, sticky="ew", padx=2)
        self.calendar_day_buttons: list[ctk.CTkButton] = []
        for index in range(42):
            button = ctk.CTkButton(
                cal, text="", height=28, width=48, font=FONT_SMALL,
                fg_color="transparent", text_color=COLORS["text"],
                hover_color=COLORS["panel_light"], corner_radius=8,
                state="disabled", command=lambda slot=index: self._calendar_pick(slot),
            )
            button.grid(row=2 + index // 7, column=index % 7, sticky="ew", padx=2, pady=1)
            self.calendar_day_buttons.append(button)
        self.calendar_detail = ctk.CTkTextbox(
            cal, height=78, font=FONT_SMALL,
            fg_color=COLORS["bg"], text_color=COLORS["text_muted"],
        )
        self.calendar_detail.grid(
            row=8, column=0, columnspan=7, sticky="ew", padx=12, pady=(6, 10)
        )
        self.calendar_detail.configure(state="disabled")

        self.log_box = ctk.CTkTextbox(
            parent, font=FONT_MONO, fg_color=COLORS["bg"], text_color=COLORS["text_muted"]
        )
        self.log_box.grid(row=3, column=0, sticky="nsew")

    # ------------------------------------------------------------------
    # Calendrier du journal (horodatages réels, aucune donnée factice)
    # ------------------------------------------------------------------
    def _calendar_shift(self, delta: int) -> None:
        month = self.calendar_month + delta
        year = self.calendar_year
        while month < 1:
            month += 12
            year -= 1
        while month > 12:
            month -= 12
            year += 1
        self.calendar_year, self.calendar_month = year, month
        self.calendar_selected_day = None
        self._refresh_calendar()

    def _calendar_today(self) -> None:
        today = datetime.now()
        self.calendar_year, self.calendar_month = today.year, today.month
        self.calendar_selected_day = None
        self._refresh_calendar()

    def _refresh_calendar(self) -> None:
        buttons = getattr(self, "calendar_day_buttons", None)
        if not buttons:
            return
        log_source = ""
        try:
            log_source = utils.read_log(limit=1000)
        except Exception:
            log_source = ""
        data = clean_history.calendar_month(
            self.calendar_year, self.calendar_month, _parse_log_entries(log_source)
        )
        self.calendar_data = data
        self.calendar_slots: dict[int, int] = {}
        self.calendar_month_label.configure(text=data["label"])
        self.calendar_total_label.configure(
            text=(
                f"{data['total_cleanings']} nettoyages  ·  "
                f"{utils.format_size(data['total_freed'])} libérés"
            )
        )
        first_slot = datetime(self.calendar_year, self.calendar_month, 1).weekday()
        last_day = calendar.monthrange(self.calendar_year, self.calendar_month)[1]
        for slot, button in enumerate(buttons):
            day = slot - first_slot + 1
            bucket = data["days"].get(day)
            button.configure(
                text="", state="disabled", fg_color="transparent",
                text_color=COLORS["text"], border_width=0,
            )
            if not 1 <= day <= last_day:
                continue
            self.calendar_slots[slot] = day
            text = str(day)
            if bucket:
                text = f"{day}\n{utils.format_size(bucket['freed_bytes'])}"
            button.configure(text=text, state="normal")
            if day == self.calendar_selected_day:
                button.configure(
                    fg_color=COLORS["accent"], text_color=COLORS["bg"], border_width=1,
                    border_color=COLORS["text"],
                )
            elif bucket:
                button.configure(
                    fg_color=tint(COLORS["accent"], 0.18), text_color=COLORS["accent"],
                )
            attach_tooltip(
                button,
                (
                    f"{bucket['cleanings']} nettoyages · "
                    f"{utils.format_size(bucket['freed_bytes'])} · "
                    f"{bucket['log_count']} lignes de journal"
                    if bucket else ""
                ),
            )
        if self.calendar_selected_day is not None:
            self._render_calendar_day(self.calendar_selected_day)

    def _calendar_pick(self, slot: int) -> None:
        day = getattr(self, "calendar_slots", {}).get(slot)
        if day is None:
            return
        self.calendar_selected_day = day
        self._refresh_calendar()

    def _render_calendar_day(self, day: int) -> None:
        box = getattr(self, "calendar_detail", None)
        if not self._alive(box):
            return
        data = getattr(self, "calendar_data", {})
        bucket = data.get("days", {}).get(day)
        box.configure(state="normal")
        box.delete("1.0", "end")
        if not bucket or not bucket["entries"]:
            box.insert("1.0", tr("Aucune activité ce jour"))
        else:
            lines = []
            for entry in bucket["entries"]:
                if entry["kind"] == "nettoyage":
                    lines.append(
                        f"{entry['time']}  NETTOYAGE  {entry['label']}  "
                        f"{utils.format_size(entry['freed_bytes'])} · "
                        f"{entry['deleted_count']} fichiers"
                    )
                else:
                    lines.append(
                        f"{entry['time']}  JOURNAL  {entry['label']}  {entry['detail']}"
                    )
            box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")

    def _on_log_filter_change(self, *_args) -> None:
        """Debounce aligné sur le mode performance (jamais de calcul lourd par frappe)."""
        if self._log_filter_timer:
            try:
                self.after_cancel(self._log_filter_timer)
            except Exception:
                pass
        self._log_filter_timer = self.after(
            self._search_debounce_ms(), self._refresh_log
        )

    def _clear_log_filters(self) -> None:
        self.log_search_var.set("")
        self.log_start_var.set("")
        self.log_end_var.set("")
        self.log_category_var.set("TOUTES")
        self._refresh_log()

    def _refresh_log(self) -> None:
        box = getattr(self, "log_box", None)
        if not self._alive(box):
            return
        self._log_filter_timer = None
        if config.LOG_FILE.exists():
            try:
                source = config.LOG_FILE.read_text(encoding="utf-8", errors="replace")
            except Exception as exc:
                source = ""
                log(f"Lecture journal impossible : {exc}", "WARNING")
        else:
            source = ""
        # Catégories/actions réellement présentes dans le journal, jamais inventées.
        _all, total, actions = filter_log_lines(source)
        values = ["TOUTES"] + actions
        combo = getattr(self, "log_category_combo", None)
        if self._alive(combo):
            combo.configure(values=values)
            if self.log_category_var.get() not in values:
                self.log_category_var.set("TOUTES")
        category = self.log_category_var.get()
        lines, total, _actions = filter_log_lines(
            source,
            self.log_search_var.get(),
            self.log_start_var.get(),
            self.log_end_var.get(),
            category,
        )
        note = ""
        if self.log_start_var.get().strip() and not _valid_log_date(self.log_start_var.get()):
            note += " (date 'DU' ignorée)"
        if self.log_end_var.get().strip() and not _valid_log_date(self.log_end_var.get()):
            note += " (date 'AU' ignorée)"
        self.log_count_label.configure(
            text=f"{len(lines)} résultat(s) sur {total} ligne(s){note}"
        )
        box.configure(state="normal")
        box.delete("1.0", "end")
        if lines:
            # Lignes affichées telles quelles, sans réécriture ni troncature.
            box.insert("1.0", "\n".join(lines))
        else:
            box.insert(
                "1.0",
                "Aucune ligne ne correspond aux filtres.\n"
                "Modifie la recherche, les dates ou la catégorie puis clique sur ACTUALISER.",
            )
        box.configure(state="disabled")

    # ==================================================================
    # 5.5.0 — Arborescence interactive : navigation lazy, sûre, en lecture
    # seule. Une seule action : envoyer à la Corbeille après résumé exact.
    # ==================================================================
    def _build_tree(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=1)

        toolbar = ctk.CTkFrame(parent, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.tree_root_var.set("")
        self.tree_entry = ctk.CTkEntry(
            toolbar, textvariable=self.tree_root_var, width=330, height=32,
            font=FONT_SMALL, placeholder_text="Dossier à ouvrir (profil / USB)",
            fg_color=COLORS["bg"], border_color=COLORS["border"],
            text_color=COLORS["text"],
        )
        self.tree_entry.pack(side="left", padx=(0, 8))
        self.tree_entry.bind("<Return>", lambda _event: self._tree_open_typed())
        self.tree_action_buttons: list[ctk.CTkButton] = []
        for label, command in (
            ("RACINES SÛRES", self._tree_show_roots),
            ("REMONTER", self._tree_up),
            ("ACTUALISER", self._tree_refresh_view),
            ("CALCULER LA TAILLE", self._tree_measure),
            ("ARRÊTER", self._tree_cancel),
        ):
            button = ctk.CTkButton(
                toolbar, text=tr(label), height=32, font=FONT_SMALL,
                anchor=rtl_anchor(), fg_color=COLORS["panel_light"],
                border_width=1, border_color=COLORS["border"],
                text_color=COLORS["text"], command=command,
            )
            button.pack(side="left", padx=(0, 6))
            self.tree_action_buttons.append(button)
            if label == "ARRÊTER":
                self.tree_stop_button = button
        self.tree_recycle_button = ctk.CTkButton(
            toolbar, text=tr("→ CORBEILLE (SÉLECTION)"), height=32, font=FONT_SMALL,
            anchor=rtl_anchor(), fg_color=tint(COLORS["danger"], 0.18),
            border_width=1, border_color=tint(COLORS["danger"], 0.45),
            text_color=COLORS["danger"], command=self._tree_recycle,
        )
        self.tree_recycle_button.pack(side="right")
        self.tree_action_buttons.append(self.tree_recycle_button)

        self.tree_status = ctk.CTkLabel(
            parent, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.tree_status.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.tree_list = ModernList(
            parent,
            columns=[
                {"key": "name", "label": "ÉLÉMENT", "font": FONT_SMALL},
                {"key": "size", "label": "TAILLE (RÉELLE SI CALCULÉE)", "width": 170, "font": FONT_SMALL},
                {"key": "modified", "label": "MODIFIÉ", "width": 120, "font": FONT_SMALL},
            ],
            row_height=30, height=380,
            on_select=self._on_tree_select, on_double=self._on_tree_double,
            on_key=self._tree_on_key,
        )
        self.tree_list.grid(row=2, column=0, sticky="nsew")
        self.tree_detail = ctk.CTkTextbox(
            parent, height=92, font=FONT_SMALL,
            fg_color=COLORS["bg"], text_color=COLORS["text_muted"],
        )
        self.tree_detail.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        self.tree_detail.configure(state="disabled")
        ctk.CTkLabel(
            parent,
            text=(
                "Flèches : naviguer  ·  Droite / double-clic : ouvrir  ·  Gauche : remonter\n"
                "Racines : profil utilisateur et lecteurs amovibles. System32, Windows, "
                "Defender et toute whitelist sont refusés. Aucune suppression directe."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(),
        ).grid(row=4, column=0, sticky="ew", pady=(4, 8))
        self._tree_show_roots()

    def _tree_set_busy(self, busy: bool) -> None:
        self.tree_busy = busy
        for button in getattr(self, "tree_action_buttons", []):
            if self._alive_button(button):
                button.configure(state="disabled" if busy else "normal")
        if busy and self._alive(getattr(self, "tree_stop_button", None)):
            self.tree_stop_button.configure(state="normal")

    def _tree_status(self, text: str) -> None:
        if self._alive(getattr(self, "tree_status", None)):
            self.tree_status.configure(text=text)

    @staticmethod
    def _tree_row(item: dict) -> dict:
        kind = str(item.get("kind", "file"))
        size = item.get("size")
        return {
            "name": f"{'▸' if kind == 'dir' else '·'} {item.get('name', '—')}",
            "size": utils.format_size(size) if isinstance(size, int) else "—",
            "modified": str(item.get("modified", ""))[:16] or "—",
            "_path": str(item.get("path", "")),
            "_kind": kind,
        }

    def _tree_show_roots(self) -> None:
        if self.tree_cancel is not None:
            self.tree_cancel.set()
        self._tree_set_busy(False)
        self.tree_path = None
        self.tree_selected_path = None
        self.tree_root_var.set("")
        roots = [self._tree_row(item) for item in tree_browser.safe_roots()]
        self.tree_rows = roots
        if self._alive(getattr(self, "tree_list", None)):
            self.tree_list.set_rows(roots)
            if roots:
                self.tree_list.select_index(0)
        self._tree_status(
            f"{len(roots)} racine(s) sûre(s) — profil utilisateur et lecteurs amovibles. "
            "Double-clic pour ouvrir, flèches pour naviguer."
        )

    def _tree_open_typed(self) -> None:
        self._tree_open(str(self.tree_root_var.get() or "").strip())

    def _tree_open(self, path: str) -> None:
        allowed, reason = tree_browser.is_safe_target(path)
        if not allowed:
            self._tree_status(reason or "Chemin refusé.")
            return
        if not Path(path).is_dir():
            self._tree_status("Cet élément est un fichier : il ne contient pas d'enfants.")
            return
        data = tree_browser.list_children(path)
        if data["error"]:
            self._tree_status(data["error"])
            return
        self.tree_path = str(path)
        self.tree_root_var.set(self.tree_path)
        rows = [self._tree_row(item) for item in data["rows"]]
        self.tree_rows = rows
        if self._alive(getattr(self, "tree_list", None)):
            self.tree_list.set_rows(rows)
            if rows:
                self.tree_list.select_index(0)
        suffix = "  ·  LIMITE D'AFFICHAGE ATTEINTE" if data["truncated"] else ""
        self._tree_status(
            f"{len(rows)} élément(s) dans {self.tree_path}."
            + (" Dossier vide." if not rows else "")
            + suffix
        )

    def _tree_up(self) -> None:
        if not self.tree_path:
            self._tree_show_roots()
            return
        parent = str(Path(self.tree_path).parent)
        allowed, _reason = tree_browser.is_safe_target(parent)
        if allowed and parent != self.tree_path:
            self._tree_open(parent)
        else:
            self._tree_show_roots()

    def _tree_refresh_view(self) -> None:
        if self.tree_path:
            allowed, _reason = tree_browser.is_safe_target(self.tree_path)
            if allowed:
                self._tree_open(self.tree_path)
                return
        self._tree_show_roots()

    def _selected_tree_row(self) -> dict | None:
        listing = getattr(self, "tree_list", None)
        if not self._alive(listing) or listing.selected is None:
            return None
        rows = getattr(self, "tree_rows", [])
        if not 0 <= listing.selected < len(rows):
            return None
        return rows[listing.selected]

    def _on_tree_select(self, row: dict) -> None:
        path = str(row.get("_path", ""))
        self.tree_selected_path = path or None
        box = getattr(self, "tree_detail", None)
        if not self._alive(box):
            return
        kind = "dossier" if row.get("_kind") == "dir" else "fichier"
        lines = [f"Chemin exact : {path}", f"Type : {kind}", f"Modifié : {row.get('modified', '—')}"]
        if kind == "fichier":
            size = row.get("size", "—")
            lines.append(f"Taille réelle (stat) : {size}")
        else:
            cached = self.tree_size_cache.get(path)
            if cached:
                lines.append(
                    f"Taille réelle mesurée : {utils.format_size(cached['bytes'])} "
                    f"sur {cached['files']} fichier(s)"
                    + (" (limite atteinte : total partiel)" if cached["truncated"] else "")
                )
            else:
                lines.append("Taille non calculée — clique sur CALCULER LA TAILLE.")
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")

    def _on_tree_double(self, row: dict) -> None:
        path = str(row.get("_path", ""))
        if not path:
            return
        if row.get("_kind") == "dir":
            self._tree_open(path)
        else:
            utils.open_in_explorer(path)

    def _tree_on_key(self, keysym: str) -> None:
        listing = getattr(self, "tree_list", None)
        if not self._alive(listing):
            return
        current = listing.selected if listing.selected is not None else -1
        if keysym == "<Up>":
            listing.select_index(max(0, current - 1))
        elif keysym == "<Down>":
            listing.select_index(min(len(self.tree_rows) - 1, current + 1))
        elif keysym == "<Left>":
            self._tree_up()
        elif keysym in ("<Right>", "<Return>"):
            row = self._selected_tree_row()
            if row:
                self._on_tree_double(row)

    def _tree_measure(self) -> None:
        if self.tree_busy:
            return
        row = self._selected_tree_row()
        if not row:
            messagebox.showinfo("Arborescence", "Sélectionne un élément dans la liste.", parent=self)
            return
        path = str(row.get("_path", ""))
        if row.get("_kind") != "dir":
            self._tree_status(f"Taille réelle du fichier : {row.get('size', '—')}")
            return
        if path in self.tree_size_cache:
            self._tree_status("Taille déjà mesurée : détail affiché ci-dessous.")
            self._on_tree_select(row)
            return
        cancel = threading.Event()
        self.tree_cancel = cancel
        self._tree_set_busy(True)
        self._tree_status("Mesure réelle en cours…")

        def progress(done: int, _total: int, message: str) -> None:
            self.after(0, lambda: self._tree_status(f"{done} fichier(s)  ·  {message}"))

        def worker() -> None:
            result = tree_browser.folder_size(path, cancel_event=cancel, progress=progress)
            self.after(0, lambda: self._tree_measure_done(path, result))

        threading.Thread(target=worker, daemon=True, name="TGC-TreeSize").start()

    def _tree_measure_done(self, path: str, result: dict) -> None:
        self._tree_set_busy(False)
        self.tree_size_cache[path] = result
        row = next((item for item in getattr(self, "tree_rows", []) if item.get("_path") == path), None)
        if row is not None:
            self._on_tree_select(row)
        note = " (limite atteinte, total partiel)" if result["truncated"] else ""
        if result["cancelled"]:
            note += " — annulé"
        self._tree_status(
            f"Taille réelle : {utils.format_size(result['bytes'])} sur "
            f"{result['files']} fichier(s){note}"
        )

    def _tree_cancel(self) -> None:
        if self.tree_cancel is not None:
            self.tree_cancel.set()
        self._tree_status("Annulation demandée…")

    def _tree_recycle(self) -> None:
        if self.tree_busy:
            return
        row = self._selected_tree_row()
        if not row:
            messagebox.showinfo("Arborescence", "Sélectionne un élément dans la liste.", parent=self)
            return
        path = str(row.get("_path", ""))

        def ask(summary: dict) -> None:
            self.after(0, lambda: self._tree_confirm_recycle(summary))

        if row.get("_kind") == "dir":
            self._tree_set_busy(True)
            self._tree_status("Préparation du résumé exact…")

            def worker() -> None:
                ask(tree_browser.describe_target(path))

            threading.Thread(target=worker, daemon=True, name="TGC-TreeSummary").start()
        else:
            ask(tree_browser.describe_target(path))

    def _tree_confirm_recycle(self, summary: dict) -> None:
        self._tree_set_busy(False)
        if not summary.get("safe"):
            messagebox.showwarning("Corbeille", summary.get("reason", "Cible refusée."), parent=self)
            return
        note = (
            "\nATTENTION : limite de fichiers atteinte, la taille affichée est partielle."
            if summary.get("truncated") else ""
        )
        message = (
            f"Chemin exact : {summary['path']}\n"
            f"Type : {summary['kind']}\n"
            f"Fichiers comptés : {summary['files']}\n"
            f"Taille réelle : {utils.format_size(summary['bytes'])}{note}\n\n"
            "Envoi à la Corbeille Windows (réversible) — aucune suppression directe.\n"
            "Continuer ?"
        )
        if not messagebox.askyesno("Envoyer à la Corbeille", message, parent=self):
            log("Arborescence : envoi à la Corbeille annulé par l'utilisateur.")
            return
        path = str(summary["path"])
        self._tree_set_busy(True)
        self._tree_status("Envoi à la Corbeille…")

        def worker() -> None:
            ok, text = storage.send_to_recycle_bin(path)
            self.after(0, lambda: self._tree_recycle_done(ok, text))

        threading.Thread(target=worker, daemon=True, name="TGC-TreeRecycle").start()

    def _tree_recycle_done(self, ok: bool, message: str) -> None:
        self._tree_set_busy(False)
        self._tree_status(message)
        if ok:
            messagebox.showinfo("Corbeille", message, parent=self)
        else:
            messagebox.showwarning("Corbeille", message, parent=self)
        self.after(120, self._tree_refresh_view)

    def _build_about(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=40, pady=16)
        scroll.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(
            scroll, fg_color=COLORS["panel"], corner_radius=20,
            border_width=1, border_color=COLORS["border"],
        )
        card.grid(row=0, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card, text="TGC", font=FONT_HERO,
            text_color=COLORS["accent"],
        ).pack(pady=(26, 6))
        ctk.CTkLabel(
            card, text="The Golden Clean", font=FONT_HERO_UI,
            text_color=COLORS["text"],
        ).pack()
        ctk.CTkLabel(
            card, text=APP_TAGLINE, font=FONT_MONO_MID,
            text_color=tint(COLORS["accent"], 0.8),
        ).pack(pady=(2, 4))
        ctk.CTkLabel(
            card, text=f"BUILD {VERSION}  ·  GEEK EDITION", font=FONT_CAPS,
            text_color=COLORS["text_muted"],
        ).pack(pady=(0, 12))
        self.update_button = ctk.CTkButton(
            card,
            text=tr("VÉRIFIER LES MISES À JOUR"),
            anchor=rtl_anchor(), font=FONT_BUTTON,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"],
            height=36,
            corner_radius=12,
            command=lambda: self._check_updates(explicit=True),
        )
        self.update_button.pack(pady=(0, 8))
        attach_tooltip(
            self.update_button,
            "Vérifie GitHub en HTTPS (stable uniquement). En mode hors ligne, "
            "une confirmation avec avertissement est demandée avant l'appel.",
        )
        # 5.9.0 — mode hors ligne forcé, état toujours visible dans À propos.
        self.offline_button = ctk.CTkButton(
            card, text="", height=34, font=FONT_SMALL, anchor=rtl_anchor(),
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._toggle_offline_mode,
        )
        self.offline_button.pack(pady=(0, 4))
        attach_tooltip(
            self.offline_button,
            "Bloque tout appel réseau automatique (updater, comparateur, assistant, "
            "Console Dev). Une vérification explicitement demandée reste possible.",
        )
        self.offline_status_label = ctk.CTkLabel(
            card, text="", font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(), wraplength=660,
        )
        self.offline_status_label.pack(pady=(0, 8))
        self._refresh_offline_ui()
        for fact in (
            "Télémétrie temps réel : CPU · RAM · GPU · Réseau · Disque",
            f"{len(cleaner.get_tasks())} modules de nettoyage certifiés sûrs",
            "Historique réel de l'espace libéré + statistiques 30 jours",
            "Or / Clair, Or / Sombre, Bleu Nuit et thème Custom au choix",
            "Texte agrandi (100 / 115 / 130 %) et mode kiosque réversible",
            "Assistant guidé et mode performance (rendu uniquement)",
            "Profils, faible encre, filtres de scan et sync LAN manuelle",
            "Windows 10 / 11  ·  moteur de monitoring séparé",
        ):
            ctk.CTkLabel(
                card, text=fact, font=FONT_BODY, text_color=COLORS["text_muted"]
            ).pack(pady=2)

        # 5.6.0 — signature GPG : valeurs publiques, jamais de secret affiché.
        ctk.CTkLabel(
            card, text=tr("SIGNATURE GPG DES RELEASES"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).pack(pady=(22, 6))
        ctk.CTkLabel(
            card, text=f"Empreinte publique : {config.GPG_FINGERPRINT}",
            font=FONT_MONO_MID, text_color=COLORS["accent"], wraplength=680,
            anchor=rtl_anchor(), justify=rtl_justify(),
        ).pack(pady=(0, 4))
        ctk.CTkLabel(
            card, text=f"Identité : {config.GPG_KEY_UID}", font=FONT_SMALL,
            text_color=COLORS["text_muted"], wraplength=680,
            anchor=rtl_anchor(), justify=rtl_justify(),
        ).pack(pady=(0, 4))
        self.gpg_status_label = ctk.CTkLabel(
            card,
            text=(
                "GnuPG détecté sur cet appareil."
                if release_signing.is_available()
                else "GnuPG absent : vérification GPG non automatique sur cet appareil."
            ),
            font=FONT_SMALL, text_color=COLORS["info"],
            anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.gpg_status_label.pack(pady=(0, 4))
        ctk.CTkLabel(
            card,
            text=(
                "Vérification automatique de l'updater : taille + SHA-256 uniquement. "
                "La vérification GPG complète nécessite GnuPG chez toi "
                "(importer la clé publique puis gpg --verify). Aucune clé privée "
                "n'est affichée ni générée par l'application."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"], wraplength=680,
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 8))
        gpg_row = ctk.CTkFrame(card, fg_color="transparent")
        gpg_row.pack(pady=(0, 10))
        ctk.CTkButton(
            gpg_row, text="VOIR LA CLÉ PUBLIQUE", height=36, width=210,
            font=FONT_SMALL, corner_radius=10,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=lambda: self._open_public_key(),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            gpg_row, text="COPIER L'EMPREINTE", height=36, width=200,
            font=FONT_SMALL, corner_radius=10,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._copy_gpg_fingerprint,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            gpg_row, text="COMMANDES DE VÉRIFICATION", height=36, width=240,
            font=FONT_SMALL, corner_radius=10,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._show_gpg_verification,
        ).pack(side="left")

        # 5.6.0 — fond photo local, contraste calculé depuis la luminance.
        ctk.CTkLabel(
            card, text=tr("FOND PHOTO LOCAL"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).pack(pady=(18, 6))
        self.photo_preview_label = ctk.CTkLabel(
            card, text="Aucune image de fond.", width=300, height=120,
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            fg_color=COLORS["panel_light"], corner_radius=10,
        )
        self.photo_preview_label.pack(pady=(0, 8))
        photo_row = ctk.CTkFrame(card, fg_color="transparent")
        photo_row.pack(pady=(0, 6))
        ctk.CTkButton(
            photo_row, text="CHOISIR UNE IMAGE", height=36, width=200,
            font=FONT_SMALL, corner_radius=10,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], command=self._choose_photo_background,
        ).pack(side="left", padx=(0, 8))
        self.photo_remove_button = ctk.CTkButton(
            photo_row, text="RETIRER L'IMAGE", height=36, width=180,
            font=FONT_SMALL, corner_radius=10, state="disabled",
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._remove_photo_background,
        )
        self.photo_remove_button.pack(side="left")
        ctk.CTkLabel(
            card,
            text="Image locale uniquement (PNG/JPEG/BMP/GIF/WebP, 12 Mo maximum). "
                 "Contraste du texte calculé depuis la luminance moyenne. "
                 "Aucun changement de géométrie, aucun rebuild après affichage.",
            font=FONT_SMALL, text_color=COLORS["text_muted"], wraplength=680,
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 10))

        # 5.6.0 — historique réel des mises à jour (registre + dossier + journal).
        ctk.CTkLabel(
            card, text=tr("HISTORIQUE DES MISES À JOUR"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).pack(pady=(18, 6))
        self.update_history_empty = ctk.CTkLabel(
            card,
            text="Aucune mise à jour téléchargée : le dossier updates et le journal "
                 "ne contiennent aucune entrée.",
            font=FONT_SMALL, text_color=COLORS["text_muted"], wraplength=660,
            anchor=rtl_anchor(), justify=rtl_justify(),
        )
        self.update_history_empty.pack(pady=(0, 8))
        self.update_history_list = ModernList(
            card,
            columns=[
                {"key": "date", "label": "DATE", "width": 140, "font": FONT_SMALL},
                {"key": "version", "label": "VERSION", "width": 80, "font": FONT_SMALL},
                {"key": "size", "label": "TAILLE", "width": 90, "font": FONT_SMALL},
                {"key": "state", "label": "ÉTAT", "width": 150, "font": FONT_SMALL},
                {"key": "sha256", "label": "SHA-256", "width": 150, "font": FONT_SMALL},
                {"key": "path", "label": "CHEMIN", "font": FONT_SMALL},
            ],
            row_height=30, height=170, on_select=self._on_update_history_select,
        )
        self.update_history_list.pack_forget()
        self.update_history_detail = ctk.CTkLabel(
            card, text="Sélectionne une ligne pour voir le chemin complet.",
            font=FONT_SMALL, text_color=COLORS["text_muted"], wraplength=680,
            anchor="w", justify="left",
        )
        self.update_history_detail.pack(pady=(0, 6))
        history_row = ctk.CTkFrame(card, fg_color="transparent")
        history_row.pack(pady=(0, 12))
        ctk.CTkButton(
            history_row, text="ACTUALISER L'HISTORIQUE", height=36, width=220,
            font=FONT_SMALL, corner_radius=10,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._refresh_update_history,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            history_row, text="OUVRIR LE DOSSIER", height=36, width=200,
            font=FONT_SMALL, corner_radius=10,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._open_update_folder,
        ).pack(side="left", padx=(0, 8))
        self.update_release_button = ctk.CTkButton(
            history_row, text="VOIR LA RELEASE", height=36, width=180,
            font=FONT_SMALL, corner_radius=10, state="disabled",
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["accent"],
            command=self._view_update_release,
        )
        self.update_release_button.pack(side="left")
        ctk.CTkButton(
            history_row, text=tr("COMPARER LES VERSIONS"), height=36, width=200,
            font=FONT_SMALL, corner_radius=10,
            fg_color=tint(COLORS["green"], 0.18), border_width=1,
            border_color=tint(COLORS["green"], 0.45), text_color=COLORS["green"],
            command=self._show_release_compare,
        ).pack(side="left")
        self._refresh_photo_ui()
        self._refresh_update_history()

        # 5.8.0 — assistant de mise à jour : guide honnête + données réelles.
        ctk.CTkLabel(
            card, text=tr("ASSISTANT MISE À JOUR"), font=FONT_H2,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).pack(pady=(20, 6))
        guide_box = ctk.CTkTextbox(
            card, height=132, font=FONT_SMALL, wrap="word",
            fg_color=COLORS["bg"], text_color=COLORS["text"],
            border_width=1, border_color=COLORS["border"], corner_radius=10,
        )
        guide_box.pack(fill="x", padx=20, pady=(0, 8))
        guide_box.insert(
            "1.0",
            "Procédure stable (aucune bêta) :\n"
            "1. Vérification de l'API publique GitHub en HTTPS, dépôt "
            f"{config.GITHUB_REPO}.\n"
            "2. Seules les releases stables sont acceptées ; taille et SHA-256 sont "
            "vérifiés avant téléchargement, puis avant lancement de l'installateur.\n"
            "3. Vérification GPG automatique : NON effectuée par l'application. "
            "Importe la clé publique puis exécute gpg --verify toi-même.\n"
            "4. Deux consentements explicites sont demandés : téléchargement, puis "
            "installation. Aucun téléchargement ni installation automatique.\n"
            "5. L'installation demande l'élévation UAC via Windows et peut être "
            "annulée. Zéro télémétrie.",
        )
        guide_box.configure(state="disabled")
        self.update_assistant_status = ctk.CTkLabel(
            card, text="Releases non chargées : clique sur ACTUALISER LES RELEASES.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            anchor=rtl_anchor(), justify=rtl_justify(), wraplength=680,
        )
        self.update_assistant_status.pack(pady=(0, 6))
        assistant_row = ctk.CTkFrame(card, fg_color="transparent")
        assistant_row.pack(fill="x", padx=20)
        self.update_assistant_boxes: dict[int, ctk.CTkTextbox] = {}
        for index in range(config.MAX_RELEASE_COMPARE):
            box = ctk.CTkTextbox(
                assistant_row, width=330, height=170, font=FONT_SMALL, wrap="word",
                fg_color=COLORS["bg"], text_color=COLORS["text_muted"],
                border_width=1, border_color=COLORS["border"], corner_radius=10,
            )
            box.grid(row=0, column=index, sticky="nsew", padx=(0, 8))
            assistant_row.grid_columnconfigure(index, weight=1)
            box.insert("1.0", "Aucune release chargée.")
            box.configure(state="disabled")
            self.update_assistant_boxes[index] = box
        assistant_buttons = ctk.CTkFrame(card, fg_color="transparent")
        assistant_buttons.pack(fill="x", padx=20, pady=(8, 12))
        self.update_assistant_button = ctk.CTkButton(
            assistant_buttons, text=tr("ACTUALISER LES RELEASES"), height=34,
            width=180, font=FONT_SMALL, anchor=rtl_anchor(),
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], command=self._refresh_update_assistant,
        )
        self.update_assistant_button.pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            assistant_buttons, text=tr("OUVRIR LES RELEASES GITHUB"), height=34,
            width=200, font=FONT_SMALL, anchor=rtl_anchor(),
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._open_releases_page,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            assistant_buttons, text=tr("VOIR LA CLÉ PUBLIQUE"), height=34,
            width=180, font=FONT_SMALL, anchor=rtl_anchor(),
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._open_public_key,
        ).pack(side="left")

        ctk.CTkLabel(
            card, text="APPARENCE", font=FONT_H2, text_color=COLORS["text"]
        ).pack(pady=(22, 8))
        appearance_row = ctk.CTkFrame(card, fg_color="transparent")
        self.appearance_buttons: dict[str, ctk.CTkButton] = {}
        for label, mode in (
            ("Or / Clair", "Light"), ("Or / Sombre", "Dark"),
            ("Bleu Nuit", "Night"), ("Custom", "Custom"),
        ):
            button = ctk.CTkButton(
                appearance_row, text=tr(label), width=110, height=34,
                anchor=rtl_anchor(), font=FONT_BODY,
                command=lambda selected_mode=mode: self._set_appearance(selected_mode),
            )
            button.pack(side="left", padx=(0, 8))
            self.appearance_buttons[mode] = button
        self._refresh_appearance_buttons()
        appearance_row.pack(pady=(0, 4))
        ctk.CTkLabel(
            card,
            text="Choix enregistré dans settings.json — conservé au prochain démarrage.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
        ).pack(pady=(0, 12))

        ctk.CTkLabel(
            card, text="THÈME PERSONNALISÉ (CUSTOM)", font=FONT_H3,
            text_color=COLORS["text"],
        ).pack(pady=(4, 6))
        custom_row = ctk.CTkFrame(card, fg_color="transparent")
        self.custom_swatches: dict[str, ctk.CTkButton] = {}
        for key, label in (
            ("custom_accent", "ACCENT"), ("custom_bg", "FOND"), ("custom_text", "TEXTE"),
        ):
            swatch = ctk.CTkButton(
                custom_row, text=label, width=110, height=34, font=FONT_SMALL,
                command=lambda color_key=key: self._choose_custom_color(color_key),
            )
            swatch.pack(side="left", padx=(0, 8))
            self.custom_swatches[key] = swatch
        self._refresh_custom_swatches()
        custom_row.pack(pady=(0, 6))
        ctk.CTkButton(
            card, text="APPLIQUER LE THÈME CUSTOM", height=32, width=260,
            font=FONT_SMALL, corner_radius=10,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], command=self._apply_custom_theme,
        ).pack(pady=(0, 4))
        ctk.CTkLabel(
            card,
            text="Couleurs #RRGGBB validées, dégradés calculés à partir du fond choisi. "
                 "Compatible avec faible encre, performance et les 3 thèmes d'origine.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify="left", anchor="w",
        ).pack(pady=(0, 12))

        ctk.CTkLabel(
            card, text="TAILLE DU TEXTE", font=FONT_H3, text_color=COLORS["text"]
        ).pack(pady=(4, 6))
        font_row = ctk.CTkFrame(card, fg_color="transparent")
        self.font_scale_buttons: dict[float, ctk.CTkButton] = {}
        for scale, label in ((1.0, "100 %"), (1.15, "115 %"), (1.30, "130 %")):
            button = ctk.CTkButton(
                font_row, text=label, width=90, height=32, font=FONT_SMALL,
                command=lambda value=scale: self._set_font_scale(value),
            )
            button.pack(side="left", padx=(0, 8))
            self.font_scale_buttons[scale] = button
        self._refresh_font_scale_buttons()
        font_row.pack(pady=(0, 4))
        ctk.CTkLabel(
            card, text="Appliqué après reconstruction sécurisée (jamais pendant un nettoyage).",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
        ).pack(pady=(0, 12))

        ctk.CTkLabel(
            card, text=tr("MINUTEUR DE SESSION"), font=FONT_H3,
            text_color=COLORS["text"], anchor=rtl_anchor(), justify=rtl_justify(),
        ).pack(pady=(4, 6))
        self.session_enabled_var = ctk.BooleanVar(value=self.session.config["enabled"])
        self.session_reminder_var = ctk.BooleanVar(value=self.session.config["reminder"])
        session_row = ctk.CTkFrame(card, fg_color="transparent")
        ctk.CTkCheckBox(
            session_row, text=tr("ACTIVER LE MINUTEUR"), variable=self.session_enabled_var,
            font=FONT_SMALL, checkbox_width=14, checkbox_height=14,
            fg_color=COLORS["accent"], hover_color=tint(COLORS["accent"], 0.7),
            command=self._toggle_session_timer,
        ).pack(side="left", padx=(0, 10))
        options = ("30", "60", "90", tr("PERSONNALISÉ"))
        current = (
            tr("PERSONNALISÉ") if self.session.config["minutes"] == 0
            else str(self.session.config["minutes"])
        )
        self.session_minutes_combo = ctk.CTkOptionMenu(
            session_row, values=options, variable=ctk.StringVar(value=current),
            width=130, height=32, font=FONT_SMALL,
            command=self._set_session_minutes,
        )
        self.session_minutes_combo.pack(side="left", padx=(0, 10))
        self.session_custom_var = ctk.StringVar(value=str(self.session.config["custom"]))
        self.session_custom_entry = ctk.CTkEntry(
            session_row, textvariable=self.session_custom_var, width=70, height=32,
            font=FONT_SMALL, placeholder_text="min",
        )
        self.session_custom_entry.pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            session_row, text="OK", width=40, height=32, font=FONT_SMALL,
            fg_color=COLORS["accent"], text_color=COLORS["bg"],
            command=self._set_session_custom,
        ).pack(side="left")
        session_row.pack(pady=(0, 6))
        ctk.CTkCheckBox(
            card, text=tr("RAPPEL : NETTOYER MAINTENANT"),
            variable=self.session_reminder_var, font=FONT_SMALL,
            checkbox_width=14, checkbox_height=14, fg_color=COLORS["accent"],
            hover_color=tint(COLORS["accent"], 0.7),
            command=self._toggle_session_reminder,
        ).pack(anchor=rtl_anchor(), pady=(0, 6))
        ctk.CTkButton(
            card, text=tr("RÉARMER"), height=30, width=130, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._rearm_session,
        ).pack(anchor=rtl_anchor(), pady=(0, 6))
        ctk.CTkLabel(
            card,
            text=(
                "Compte à rebours dans la barre latérale. À la fin : notification locale "
                "uniquement — aucun nettoyage, aucune fermeture, aucune donnée envoyée."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 12))
        self._refresh_session_ui()

        ctk.CTkLabel(
            card, text="MODE KIOSQUE", font=FONT_H3, text_color=COLORS["text"]
        ).pack(pady=(4, 6))
        self.kiosk_toggle_button = ctk.CTkButton(
            card, text="MODE KIOSQUE : OFF  (clic = ON)", height=34, width=300,
            font=FONT_SMALL, corner_radius=10, command=self._toggle_kiosk,
        )
        self._refresh_kiosk_ui()
        self.kiosk_toggle_button.pack(pady=(0, 4))
        ctk.CTkLabel(
            card,
            text="Plein écran, navigation masquée, sortie par Échap ou bouton dédié avec "
                 "confirmation. Ce n'est PAS un verrouillage de sécurité : Windows reste "
                 "accessible (Alt+Tab). Defender, antivirus, pare-feu, nettoyage et "
                 "monitoring restent inchangés.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify="left", anchor="w",
        ).pack(pady=(0, 12))

        ctk.CTkLabel(
            card, text=tr("RENDU"), font=FONT_H2, text_color=COLORS["text"]
        ).pack(pady=(10, 6))
        self.low_ink_button = ctk.CTkButton(
            card, text=tr("FAIBLE ENCRE"), height=36, width=260, font=FONT_BODY,
            anchor=rtl_anchor(), corner_radius=10, command=self._toggle_low_ink,
        )
        self.low_ink_button.pack(pady=(0, 4))
        self._refresh_low_ink_ui()
        attach_tooltip(
            self.low_ink_button,
            "Unis, pas de dégradés ni de halos. Compatible avec les 3 thèmes "
            "et le mode performance — nettoyage et monitoring inchangés.",
        )
        ctk.CTkLabel(
            card,
            text="Unis, pas de dégradés ni de halos. Compatible avec les 3 thèmes "
                 "et le mode performance — nettoyage et monitoring inchangés.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 6))

        self.high_contrast_button = ctk.CTkButton(
            card, text=tr("CONTRASTE ÉLEVÉ"), height=36, width=260,
            font=FONT_BODY, anchor=rtl_anchor(), corner_radius=10,
            command=self._toggle_high_contrast,
        )
        self.high_contrast_button.pack(pady=(0, 4))
        self._refresh_high_contrast_ui()
        attach_tooltip(
            self.high_contrast_button,
            "Contraste renforcé : compatible avec tous les thèmes et le rendu plat.",
        )
        ctk.CTkLabel(
            card,
            text="Contraste renforcé : compatible avec tous les thèmes et le rendu plat.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 12))

        # 5.7.0 — mode dyslexie : appliqué en place, sans rebuild ni décalage.
        self.dyslexia_button = ctk.CTkButton(
            card, text="", height=36, width=260, font=FONT_BODY,
            anchor=rtl_anchor(), corner_radius=10,
            command=self._toggle_dyslexia,
        )
        self.dyslexia_button.pack(pady=(0, 4))
        self._refresh_dyslexia_ui()
        attach_tooltip(
            self.dyslexia_button,
            "Police lisible et espacement généreux, sans reconstruction de l'interface.",
        )
        ctk.CTkLabel(
            card,
            text=(
                "Mode dyslexie : police lisible (Consolas / Segoe UI selon disponibilité) "
                "et lignes espacées dans les zones de texte à hauteur fixe, contraste doux "
                "sur l'ensemble des libellés. Aucun déplacement de widgets, aucun rebuild "
                "après affichage ; les 4 thèmes, le contraste élevé et l'arabe restent inchangés."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"], wraplength=680,
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 8))
        self.dyslexia_preview = ctk.CTkTextbox(
            card, height=88, font=FONT_SMALL, wrap="word",
            fg_color=COLORS["bg"], text_color=COLORS["text"],
            border_width=1, border_color=COLORS["border"], corner_radius=10,
        )
        self.dyslexia_preview.pack(fill="x", padx=20, pady=(0, 12))
        self.dyslexia_preview.insert(
            "1.0",
            "Zone de lecture — active le mode dyslexie pour lire les notes, "
            "journaux et rapports avec une police espacée et un contraste doux. "
            "Aucune donnée n'est envoyée ni simulée ici.",
        )
        self.dyslexia_preview.configure(state="disabled")

        self.sound_button = ctk.CTkButton(
            card, text="", height=36, width=260, font=FONT_BODY,
            anchor=rtl_anchor(), corner_radius=10,
            command=self._toggle_sound,
        )
        self.sound_button.pack(pady=(0, 4))
        self._refresh_sound_ui()
        ctk.CTkLabel(
            card,
            text=(
                "Sons courts de fin de scan, de nettoyage et de mise à jour (winsound). "
                "Désactivables à tout moment ; muets en mode performance."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"], wraplength=680,
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 12))

        # 5.8.0 — densité compacte appliquée en place, sans rebuild ni décalage.
        self.compact_button = ctk.CTkButton(
            card, text="", height=36, width=260, font=FONT_BODY,
            anchor=rtl_anchor(), corner_radius=10,
            command=self._toggle_compact,
        )
        self.compact_button.pack(pady=(0, 4))
        self._refresh_compact_ui()
        attach_tooltip(
            self.compact_button,
            "Boutons et grands titres resserrés, cibles gardées à 30 px minimum. "
            "Aucune reconstruction ni déplacement de conteneur.",
        )
        ctk.CTkLabel(
            card,
            text=(
                "Mode compact : boutons et titres resserrés sur place, cibles tactiles "
                "et clavier conservées (30 px minimum). Aucun déplacement de frame, "
                "aucun rebuild ; compatible avec les 4 thèmes, FR/AR, contraste élevé "
                "et mode dyslexie."
            ),
            font=FONT_SMALL, text_color=COLORS["text_muted"], wraplength=680,
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 12))

        ctk.CTkLabel(
            card, text=tr("LANGUE"), font=FONT_H3, text_color=COLORS["text"]
        ).pack(pady=(4, 6))
        language_row = ctk.CTkFrame(card, fg_color="transparent")
        self.language_buttons: dict[str, ctk.CTkButton] = {}
        for code, label in (("fr", "Français"), ("ar", "العربية")):
            button = ctk.CTkButton(
                language_row, text=label, width=110, height=32,
                font=FONT_SMALL, anchor=rtl_anchor(), corner_radius=10,
                command=lambda value=code: self._toggle_language(value),
            )
            button.pack(side="left", padx=(0, 8))
            self.language_buttons[code] = button
        self._refresh_language_ui()
        attach_tooltip(
            self.language_buttons["ar"],
            "Français par défaut. Le RTL natif n'est pas pris en charge par Tkinter.",
        )
        language_row.pack(pady=(0, 4))
        ctk.CTkLabel(
            card,
            text="Français par défaut. Tkinter ne gère pas le RTL natif : "
                 "seuls les libellés sont alignés à droite en arabe.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify=rtl_justify(), anchor=rtl_anchor(),
        ).pack(pady=(0, 12))

        ctk.CTkLabel(
            card, text=tr("PRÉFÉRENCES"), font=FONT_H2, text_color=COLORS["text"]
        ).pack(pady=(10, 6))
        preferences_row = ctk.CTkFrame(card, fg_color="transparent")
        preferences_row.pack(pady=(0, 4))
        ctk.CTkButton(
            preferences_row, text="EXPORTER LES RÉGLAGES", height=36, width=200,
            font=FONT_SMALL, corner_radius=10,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._export_preferences,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            preferences_row, text="IMPORTER LES RÉGLAGES", height=36, width=200,
            font=FONT_SMALL, corner_radius=10,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._import_preferences,
        ).pack(side="left")
        ctk.CTkLabel(
            card,
            text="Export : préférences, profils, applications protégées, widgets et "
                 "étiquettes personnalisées, signés HMAC avec clé locale non exportée. "
                 "Journal, backups et secrets exclus. Import non signé soumis à "
                 "confirmation explicite.",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
            justify="left", anchor="w",
        ).pack(pady=(0, 8))
        ctk.CTkButton(
            card, text="GÉNÉRER UN RAPPORT HTML LOCAL", height=34, width=280,
            font=FONT_SMALL, corner_radius=10,
            fg_color=tint(COLORS["green"], 0.18), border_width=1,
            border_color=tint(COLORS["green"], 0.45), text_color=COLORS["green"],
            command=self._export_html_report,
        ).pack(pady=(0, 12))

        ctk.CTkLabel(
            card, text="ENGAGEMENTS", font=FONT_H2, text_color=COLORS["text"]
        ).pack(pady=(12, 10))
        for item in (
            "Zéro fichier système modifié.",
            "Defender, antivirus et pare-feu jamais touchés.",
            "Processus critiques et sécurité protégés.",
            "Tes applications protégées jamais fermées.",
            "Démarrage réversible, journal complet.",
        ):
            ctk.CTkLabel(
                card, text=f"−  {item}", font=FONT_BODY,
                text_color=COLORS["text"], anchor="w",
            ).pack(fill="x", padx=80, pady=3)

        ctk.CTkLabel(
            card, text="SÉCURITÉ — CE QUE L'APP NE TOUCHE JAMAIS",
            font=FONT_H2, text_color=COLORS["text"],
        ).pack(pady=(22, 8))
        security_box = ctk.CTkTextbox(
            card, height=300, font=FONT_SMALL, wrap="word",
            fg_color=COLORS["bg"], text_color=COLORS["text"],
            border_width=1, border_color=COLORS["border"],
            corner_radius=12,
        )
        security_box.pack(fill="x", padx=20, pady=(0, 12))
        security_box.insert("1.0", security_summary())
        security_box.configure(state="disabled")  # panneau strictement en lecture seule

        ctk.CTkLabel(
            card, text="FLUIDE. PROPRE. SÉCURISÉ.  —  YOUSSEF",
            font=FONT_MONO, text_color=COLORS["accent"],
        ).pack(pady=(16, 24))

    def _show_release_compare(self) -> None:
        """Raccourci À propos → Console Dev, écran de comparaison des releases."""
        self.show_view("dev")
        self._refresh_release_compare()

    def _refresh_release_compare(self) -> None:
        """Récupère les deux dernières releases en arrière-plan (jamais sur la UI)."""
        if self.offline_mode:
            self._finish_release_compare([], self.release_compare_generation)
            status = getattr(self, "release_compare_status", None)
            if self._alive(status):
                status.configure(text="Mode hors ligne : aucune requête réseau effectuée.")
            return
        if self.release_compare_busy:
            return
        self.release_compare_busy = True
        self.release_compare_generation += 1
        generation = self.release_compare_generation
        status = getattr(self, "release_compare_status", None)
        if self._alive(status):
            status.configure(text="Lecture de l'API GitHub en cours…")
        button = getattr(self, "release_compare_button", None)
        if self._alive(button):
            button.configure(state="disabled")

        def worker() -> None:
            try:
                releases = updater.fetch_recent_releases()
            except Exception as exc:
                log(f"Comparateur : échec ({exc})", "WARNING")
                releases = []
            try:
                self.after(
                    0, lambda: self._finish_release_compare(releases, generation)
                )
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True, name="tgc-release-compare").start()

    def _release_compare_text(self, release: dict | None) -> str:
        """Texte factuel d'une release ; '' partout là où GitHub n'a rien fourni."""
        if not release:
            return "Aucune release récupérée."
        size = int(release.get("size") or 0)
        sha = str(release.get("sha256") or "")
        lines = [
            f"TAG      : {release.get('tag', '')}",
            f"DATE     : {release.get('date', '') or 'non fournie'}",
            f"TAILLE   : {utils.format_size(size) if size else 'non fournie'}",
            f"SHA-256  : {sha or 'non fournie'}",
            f"ASSET    : {release.get('name', '') or 'non fourni'}",
            f"LIEN     : {release.get('download_url', '') or 'non fourni'}",
            "",
            "NOTES",
            str(release.get("notes") or "").strip() or "aucune note fournie",
        ]
        return "\n".join(lines)

    def _finish_release_compare(self, releases: list[dict], generation: int) -> None:
        """Affiche uniquement les données réellement reçues, ou un état vide."""
        if generation != self.release_compare_generation:
            return
        self.release_compare_busy = False
        self.release_compare_results = list(releases or [])
        button = getattr(self, "release_compare_button", None)
        if self._alive(button):
            button.configure(state="normal")
        status = getattr(self, "release_compare_status", None)
        if self._alive(status):
            status.configure(
                text=(
                    f"{len(releases)} release(s) stable(s) lue(s) sur GitHub."
                    if releases else "Réseau indisponible ou aucune release stable : écran vide."
                )
            )
        boxes = getattr(self, "release_compare_boxes", {})
        for index in range(config.MAX_RELEASE_COMPARE):
            box = boxes.get(index)
            if not self._alive(box):
                continue
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert(
                "1.0",
                self._release_compare_text(
                    releases[index] if index < len(releases) else None
                ),
            )
            box.configure(state="disabled")
            link = getattr(self, "release_compare_links", {}).get(index)
            if self._alive(link):
                link.configure(state=(
                    "normal" if index < len(releases)
                    and str(releases[index].get("download_url") or "") else "disabled"
                ))

    # ------------------------------------------------------------------
    # 5.8.0 — assistant de mise à jour (À propos) : données GitHub réelles.
    # ------------------------------------------------------------------
    def _release_assistant_text(self, release: dict | None) -> str:
        """Release réelle + rappel explicite que GPG n'est pas vérifié ici."""
        if not release:
            return "Aucune release récupérée (réseau indisponible ou liste vide)."
        return self._release_compare_text(release) + (
            "\n\nGPG : aucune vérification automatique dans l'application. "
            "Empreinte publique à contrôler manuellement : "
            f"{config.GPG_FINGERPRINT}."
        )

    def _refresh_update_assistant(self) -> None:
        """Lit les deux dernières releases stables hors du thread UI."""
        if self.offline_mode:
            self._finish_update_assistant([], self.update_assistant_generation)
            status = getattr(self, "update_assistant_status", None)
            if self._alive(status):
                status.configure(
                    text="Mode hors ligne : aucune requête réseau effectuée, aucun chiffre inventé."
                )
            return
        if self.update_assistant_busy:
            return
        self.update_assistant_busy = True
        self.update_assistant_generation += 1
        generation = self.update_assistant_generation
        status = getattr(self, "update_assistant_status", None)
        if self._alive(status):
            status.configure(text="Lecture de l'API GitHub en cours…")
        button = getattr(self, "update_assistant_button", None)
        if self._alive(button):
            button.configure(state="disabled")

        def worker() -> None:
            try:
                releases = updater.fetch_recent_releases()
            except Exception as exc:
                log(f"Assistant mise à jour : échec ({exc})", "WARNING")
                releases = []
            # Aucun appel Tk depuis le thread : le résultat est repassé par une
            # file lue sur le thread UI, comme pour le nettoyage.
            self.update_assistant_queue.put((generation, releases))

        threading.Thread(target=worker, daemon=True, name="tgc-update-assistant").start()
        self.after(60, self._poll_update_assistant)

    def _poll_update_assistant(self) -> None:
        """Relit la file sur le thread UI, sans appel Tk depuis le worker."""
        try:
            generation, releases = self.update_assistant_queue.get_nowait()
        except queue.Empty:
            if self.update_assistant_busy and self.winfo_exists():
                self.after(60, self._poll_update_assistant)
            return
        self._finish_update_assistant(releases, generation)

    def _finish_update_assistant(self, releases: list[dict], generation: int) -> None:
        """Affiche uniquement les valeurs réellement reçues de l'API GitHub."""
        if generation != self.update_assistant_generation:
            return
        self.update_assistant_busy = False
        self.update_assistant_results = list(releases or [])
        button = getattr(self, "update_assistant_button", None)
        if self._alive(button):
            button.configure(state="normal")
        status = getattr(self, "update_assistant_status", None)
        if self._alive(status):
            status.configure(
                text=(
                    f"{len(releases)} release(s) stable(s) lue(s) sur GitHub. "
                    "Tailles et SHA-256 affichés tels que fournis par l'API."
                    if releases else
                    "Aucune release stable lue : réseau indisponible ou liste vide. "
                    "Aucune valeur n'est inventée."
                )
            )
        for index, box in getattr(self, "update_assistant_boxes", {}).items():
            if not self._alive(box):
                continue
            box.configure(state="normal")
            box.delete("1.0", "end")
            release = self.update_assistant_results[index] if index < len(self.update_assistant_results) else None
            box.insert("1.0", self._release_assistant_text(release))
            box.configure(state="disabled")

    def _open_releases_page(self) -> None:
        """Ouvre la page publique des releases du dépôt configuré."""
        url = f"https://github.com/{config.GITHUB_REPO}/releases"
        webbrowser.open_new_tab(url)
        log(f"Page des releases ouverte : {url}")

    def _open_release_link(self, index: int) -> None:
        """Ouvre le lien direct réel fourni par GitHub (jamais une URL inventée)."""
        if index >= len(self.release_compare_results):
            return
        url = str(self.release_compare_results[index].get("download_url") or "")
        if not url.startswith("https://"):
            messagebox.showinfo("Comparateur", "Aucun lien direct fourni par GitHub.", parent=self)
            return
        webbrowser.open_new_tab(url)
        log(f"Comparateur : lien direct ouvert pour {self.release_compare_results[index].get('tag', '')}.")

    def _open_public_key(self) -> None:
        webbrowser.open_new_tab(config.GPG_PUBLIC_KEY_URL)
        log(f"Clé publique GPG ouverte : {config.GPG_PUBLIC_KEY_URL}")

    def _copy_gpg_fingerprint(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(config.GPG_FINGERPRINT)
        log("Empreinte GPG publique copiée.")

    def _show_gpg_verification(self) -> None:
        messagebox.showinfo(
            "Vérification GPG",
            release_signing.verification_hint(),
            parent=self,
        )

    def _refresh_update_history(self) -> None:
        """Lit le dossier updates et le journal hors thread UI."""
        self.update_history_generation += 1
        generation = self.update_history_generation

        def worker() -> None:
            try:
                entries = updater.collect_update_history(compute_hashes=True)
            except Exception as exc:
                log(f"Historique des mises à jour : {exc}", "WARNING")
                entries = []
            # Tkinter n'autorise pas winfo_exists() hors du thread UI : on
            # repasse uniquement par after(), comme les autres workers du projet.
            try:
                self.after(0, lambda: self._finish_update_history(entries, generation))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True, name="tgc-update-history").start()

    def _finish_update_history(self, entries: list[dict], generation: int) -> None:
        if generation != self.update_history_generation or not self._alive(
            getattr(self, "update_history_list", None)
        ):
            return
        rows: list[dict] = []
        for entry in entries:
            digest = str(entry.get("sha256") or "")
            rows.append(
                {
                    "date": str(entry.get("date") or "").replace("T", " ")[:19] or "—",
                    "version": str(entry.get("version") or "") or "—",
                    "size": utils.format_size(int(entry.get("size") or 0)),
                    "state": str(entry.get("state") or "") or "—",
                    "sha256": (digest[:12] + "…") if len(digest) >= 12 else "—",
                    "path": str(entry.get("path") or ""),
                    "html_url": str(entry.get("html_url") or ""),
                    "size_bytes": int(entry.get("size") or 0),
                    "digest": digest,
                }
            )
        listing = self.update_history_list
        listing.set_rows(rows)
        if rows:
            self.update_history_empty.pack_forget()
            if not getattr(self, "update_history_list_visible", False):
                listing.pack(fill="x", padx=12, pady=(0, 6))
                self.update_history_list_visible = True
        else:
            listing.pack_forget()
            self.update_history_list_visible = False
            self.update_history_empty.pack(pady=(0, 8))
        self.selected_update_entry = None
        detail = getattr(self, "update_history_detail", None)
        if self._alive(detail):
            detail.configure(text="Sélectionne une ligne pour voir le chemin complet.")
        button = getattr(self, "update_release_button", None)
        if self._alive(button):
            button.configure(state="disabled")

    def _on_update_history_select(self, row: dict) -> None:
        self.selected_update_entry = row
        detail = getattr(self, "update_history_detail", None)
        if self._alive(detail):
            detail.configure(
                text=(
                    f"Chemin : {row.get('path', '')}\n"
                    f"Taille : {utils.format_size(int(row.get('size_bytes') or 0))} · "
                    f"SHA-256 : {row.get('digest') or '—'}\n"
                    f"État : {row.get('state', '')}"
                )
            )
        button = getattr(self, "update_release_button", None)
        url = str(row.get("html_url") or "")
        if self._alive(button):
            button.configure(state="normal" if url.startswith("https://github.com/") else "disabled")

    def _open_update_folder(self) -> None:
        config.ensure_app_dirs()
        utils.open_in_explorer(updater.UPDATE_DIR)

    def _view_update_release(self) -> None:
        row = self.selected_update_entry or {}
        url = str(row.get("html_url") or "")
        if not url.startswith("https://github.com/"):
            log("Lien de release absent ou invalide pour cette entrée.", "WARNING")
            return
        webbrowser.open_new_tab(url)

    # ==================================================================
    # Console DEV (onglet 11) — suivi local, versions, builds, publication.
    # Tout est déclenché par un clic ; le PAT reste en mémoire, jamais logué.
    # ==================================================================
    def _dev_on_show(self) -> None:
        self._dev_refresh_versions()
        self._dev_render_changes()
        self._dev_refresh_git()
        self._dev_refresh_links()
        self._dev_start_watch()

    def _dev_start_watch(self) -> None:
        if self.dev_watch_timer is None and self._ui_ready and self.winfo_exists():
            self.dev_watch_timer = self.after(2000, self._dev_watch_tick)

    def _dev_watch_tick(self) -> None:
        self.dev_watch_timer = None
        if not self.winfo_exists():
            return
        for key, root in (("pc", DEV_PC_ROOT), ("android", DEV_FLUTTER_ROOT)):
            try:
                snapshot = _dev_scan_tree(root)
            except Exception as exc:
                log(f"Console dev : surveillance {key} impossible ({exc})", "WARNING")
                continue
            previous = self.dev_watch_state.get(key)
            if previous is not None:
                for relative, meta in snapshot.items():
                    if relative not in previous:
                        state = "NOUVEAU"
                    elif previous[relative] != meta:
                        state = "MODIFIÉ"
                    else:
                        continue
                    stamp, size = meta
                    self.dev_changes.append(
                        {
                            "etat": state,
                            "projet": DEV_REPOS[key]["label"],
                            "path": relative,
                            "size": utils.format_size(size),
                            "time": datetime.fromtimestamp(stamp / 1_000_000_000).strftime("%H:%M:%S"),
                        }
                    )
            self.dev_watch_state[key] = snapshot
        self.dev_changes = self.dev_changes[-60:]
        self._dev_render_changes()
        self.dev_watch_timer = self.after(2000, self._dev_watch_tick)

    def _dev_render_changes(self) -> None:
        listing = getattr(self, "dev_change_list", None)
        if self._alive(listing):
            listing.set_rows(list(self.dev_changes))
        label = getattr(self, "dev_watch_count", None)
        if self._alive(label):
            indexed = sum(len(snapshot) for snapshot in self.dev_watch_state.values())
            label.configure(
                text=(
                    f"{len(self.dev_changes)} modification(s) récente(s) · "
                    f"{indexed} fichier(s) indexé(s) · lecture toutes les 2 s"
                )
            )

    def _dev_refresh_git(self) -> None:
        """git en arrière-plan : jamais de blocage de l'interface (A→Z 5.6.0)."""
        if self.dev_git_busy:
            return
        self.dev_git_busy = True
        self.dev_git_generation += 1
        generation = self.dev_git_generation
        for attribute in ("dev_git_pc", "dev_git_android"):
            box = getattr(self, attribute, None)
            if self._alive(box):
                box.configure(state="normal")
                box.delete("1.0", "end")
                box.insert("1.0", "Lecture git en cours…")
                box.configure(state="disabled")

        def worker() -> None:
            texts = {}
            for key in ("pc", "android"):
                root = DEV_REPOS[key]["root"]
                texts[key] = (
                    "$ git status --short\n"
                    + _dev_git_output(root, "status", "--short")
                    + "\n\n$ git diff --stat\n"
                    + _dev_git_output(root, "diff", "--stat")
                )
            try:
                self.after(0, lambda: self._dev_finish_git(texts, generation))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True, name="tgc-dev-git").start()

    def _dev_finish_git(self, texts: dict[str, str], generation: int) -> None:
        self.dev_git_busy = False
        if generation != self.dev_git_generation:
            return
        for key, attribute in (("pc", "dev_git_pc"), ("android", "dev_git_android")):
            box = getattr(self, attribute, None)
            if self._alive(box):
                box.configure(state="normal")
                box.delete("1.0", "end")
                box.insert("1.0", texts.get(key, ""))
                box.configure(state="disabled")
        log("Console dev : état git actualisé (lecture seule).")

    def _dev_refresh_versions(self) -> None:
        pc_config = DEV_PC_ROOT / "youssef_tuto14" / "config.py"
        pc_installer = DEV_PC_ROOT / "installer.py"
        android_config = DEV_FLUTTER_ROOT / "lib" / "config.dart"
        android_pubspec = DEV_FLUTTER_ROOT / "pubspec.yaml"
        pattern_py = r'(?m)^VERSION\s*=\s*"([^"]+)"'
        pattern_init = r'(?m)^__version__\s*=\s*"([^"]+)"'
        pattern_dart = r"static const String version\s*=\s*'([^']+)'"
        pattern_pubspec = r"(?m)^version:\s*(\d+\.\d+\.\d+)"
        pc_values = (
            f"config.py  {_dev_read_version(pc_config, pattern_py)}"
            f"    ·    installer.py  {_dev_read_version(pc_installer, pattern_py)}"
        )
        android_values = (
            f"config.dart  {_dev_read_version(android_config, pattern_dart)}"
            f"    ·    pubspec.yaml  {_dev_read_version(android_pubspec, pattern_pubspec)}"
        )
        label = getattr(self, "dev_pc_versions", None)
        if self._alive(label):
            label.configure(text=pc_values)
        label = getattr(self, "dev_android_versions", None)
        if self._alive(label):
            label.configure(text=android_values)
        if not str(self.dev_pc_next_var.get() or "").strip():
            self.dev_pc_next_var.set(_dev_read_version(pc_config, pattern_py))
        if not str(self.dev_android_next_var.get() or "").strip():
            self.dev_android_next_var.set(_dev_read_version(android_config, pattern_dart))
        # Hachage des artefacts en arrière-plan (peut faire plusieurs Mo).
        if self.dev_artifact_busy:
            return
        self.dev_artifact_busy = True
        self.dev_artifact_generation += 1
        generation = self.dev_artifact_generation

        def worker() -> None:
            try:
                sizes = {key: _dev_artifact_info(DEV_REPOS[key]["artifact"])
                         for key in ("pc", "android")}
                try:
                    self.after(0, lambda: self._dev_finish_artifacts(sizes, generation))
                except Exception:
                    pass
            except Exception as exc:
                log(f"Console dev : hachage artefact impossible ({exc})", "WARNING")
                self.dev_artifact_busy = False

        threading.Thread(target=worker, daemon=True, name="tgc-dev-artifacts").start()

    def _dev_finish_artifacts(self, sizes: dict, generation: int) -> None:
        self.dev_artifact_busy = False
        if generation != self.dev_artifact_generation:
            return
        for key, attribute in (("pc", "dev_artifact_pc"), ("android", "dev_artifact_android")):
            target = getattr(self, attribute, None)
            if not self._alive(target):
                continue
            size, digest = sizes.get(key, (0, "—"))
            target.configure(
                text=(
                    f"{DEV_REPOS[key]['artifact'].name} : "
                    f"{utils.format_size(size)} · SHA-256 {digest[:16]}…"
                    if size else "Artefact absent — lance d'abord le build."
                )
            )

    def _dev_refresh_links(self) -> None:
        for key, labels in (
            ("pc", ("dev_link_page_pc", "dev_link_direct_pc")),
            ("android", ("dev_link_page_android", "dev_link_direct_android")),
        ):
            links = self.dev_release_links.get(key, {})
            for attribute, field in zip(labels, ("page", "direct")):
                widget = getattr(self, attribute, None)
                if self._alive(widget):
                    widget.configure(text=links.get(field) or "—")
            button = getattr(self, f"dev_copy_{key}", None)
            if self._alive(button):
                button.configure(state="normal" if links.get("direct") else "disabled")

    def _dev_set_progress(self, value: int | None, text: str) -> None:
        bar = getattr(self, "dev_progress", None)
        if self._alive(bar) and value is not None:
            bar.set(max(0, min(100, int(value))) / 100.0)
        label = getattr(self, "dev_status", None)
        if self._alive(label):
            prefix = f"{int(value)} % — " if value is not None else ""
            label.configure(text=prefix + str(text)[:140])

    def _dev_apply_versions(self) -> None:
        if self.dev_busy:
            messagebox.showinfo("Occupé", "Une opération console dev est déjà en cours.", parent=self)
            return
        pc_new = str(self.dev_pc_next_var.get() or "").strip()
        android_new = str(self.dev_android_next_var.get() or "").strip()
        if not _dev_semver_ok(pc_new) or not _dev_semver_ok(android_new):
            messagebox.showerror(
                "Versions",
                "Utilise une version stable au format X.Y.Z (ex. 5.9.0).\n"
                "Aucun suffixe bêta / rc n'est accepté.",
                parent=self,
            )
            return
        if not messagebox.askyesno(
            "Appliquer les versions",
            f"PC : {pc_new}\nAndroid : {android_new}\n\n"
            "Les fichiers de version seront sauvegardés avant modification.\n"
            "README.md n'est jamais modifié. Continuer ?",
            parent=self,
        ):
            log("Console dev : application des versions annulée.")
            return
        pattern_py = r'(?m)^(VERSION\s*=\s*")[^"]+(")'
        pattern_init = r'(?m)^(__version__\s*=\s*")[^"]+(")'
        pattern_dart = r"(static const String version\s*=\s*')[^']+(')"
        pattern_pubspec = r"(?m)^([ \t]*version:[ \t]*)\d+\.\d+\.\d+((\+\d+)?)"
        plan = [
            (DEV_PC_ROOT, "youssef_tuto14/config.py", pattern_py, pc_new),
            (DEV_PC_ROOT, "youssef_tuto14/version.py", pattern_py, pc_new),
            (DEV_PC_ROOT, "youssef_tuto14/__init__.py", pattern_init, pc_new),
            (DEV_PC_ROOT, "installer.py", pattern_py, pc_new),
            (DEV_FLUTTER_ROOT, "lib/config.dart", pattern_dart, android_new),
            (DEV_FLUTTER_ROOT, "pubspec.yaml", pattern_pubspec, android_new),
        ]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_root = config.BACKUP_DIR / "dev_console" / stamp
        written: list[str] = []
        try:
            for root, relative, pattern, version in plan:
                source = root / relative
                if not source.is_file():
                    raise RuntimeError(f"Fichier introuvable : {source}")
                original = source.read_text(encoding="utf-8")
                # group(1) = préfixe, group(2) = suffixe éventuel (+build).
                replacement = lambda m, v=version: f"{m.group(1)}{v}{m.group(2)}"
                updated, count = re.subn(pattern, replacement, original, count=1)
                if count != 1:
                    raise RuntimeError(f"Motif de version introuvable dans {relative}")
                if updated == original:
                    continue
                backup = backup_root / root.name / relative
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, backup)
                temporary = Path(str(source) + ".devtmp")
                temporary.write_text(updated, encoding="utf-8")
                temporary.replace(source)
                written.append(relative)
        except Exception as exc:
            log(f"Console dev : échec application versions ({exc})", "WARNING")
            messagebox.showerror("Versions", f"Application impossible :\n{exc}", parent=self)
            return
        log(
            f"Console dev : versions appliquées (PC {pc_new}, Android {android_new}) "
            f"à {', '.join(written)} ; sauvegarde {backup_root}."
        )
        self._dev_refresh_versions()
        messagebox.showinfo(
            "Versions",
            f"Versions appliquées : PC {pc_new}, Android {android_new}.\n"
            f"{len(written)} fichier(s) modifié(s).\nSauvegarde : {backup_root}\n\n"
            "Redémarre l'application pour afficher la nouvelle version PC.",
            parent=self,
        )

    def _dev_build(self, kind: str) -> None:
        if self.dev_busy:
            messagebox.showinfo("Occupé", "Une opération console dev est déjà en cours.", parent=self)
            return
        spec = DEV_REPOS[kind]
        if kind == "pc":
            command = '"build.bat"'
            use_shell = True
        else:
            flutter = Path(r"C:\Users\youssef\Desktop\flutter_windows_3.50.1-stable\flutter\bin\flutter.bat")
            executable = str(flutter) if flutter.exists() else (shutil.which("flutter") or "flutter")
            command = [executable, "build", "apk", "--release"]
            use_shell = False
        self.dev_busy = True
        self._dev_set_progress(1, f"BUILD {spec['label']} : lancement…")
        log(f"Console dev : build {spec['label']} lancé.")

        def worker() -> None:
            try:
                process = subprocess.Popen(
                    command, cwd=str(spec["root"]),
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1, shell=use_shell,
                    stdin=subprocess.DEVNULL,
                )
                if process.stdout is not None:
                    for line in iter(process.stdout.readline, ""):
                        text = line.rstrip()
                        if text:
                            percent = _dev_parse_progress(text, kind)
                            self.after(0, lambda p=percent, t=text: self._dev_set_progress(p, t))
                code = process.wait()
                if code != 0:
                    self.after(0, lambda: self._dev_build_failed(kind, f"code de sortie {code}"))
                    return
                size, digest = _dev_artifact_info(spec["artifact"])
                self.after(0, lambda s=size, h=digest: self._dev_build_done(kind, s, h))
            except Exception as exc:
                self.after(0, lambda e=exc: self._dev_build_failed(kind, str(e)))

        threading.Thread(target=worker, daemon=True, name=f"tgc-build-{kind}").start()

    def _dev_build_done(self, kind: str, size: int, digest: str) -> None:
        self.dev_busy = False
        self._dev_set_progress(100, f"BUILD {DEV_REPOS[kind]['label']} terminé.")
        self._dev_refresh_versions()
        log(
            f"Console dev : build {DEV_REPOS[kind]['label']} terminé — "
            f"{utils.format_size(size)}, SHA-256 {digest}."
        )
        messagebox.showinfo(
            "Build",
            f"Build {DEV_REPOS[kind]['label']} terminé.\n"
            f"Taille : {utils.format_size(size)}\nSHA-256 : {digest}",
            parent=self,
        )

    def _dev_build_failed(self, kind: str, detail: str) -> None:
        self.dev_busy = False
        self._dev_set_progress(None, f"BUILD {DEV_REPOS[kind]['label']} échoué : {detail[:100]}")
        log(f"Console dev : build {DEV_REPOS[kind]['label']} échoué ({detail}).", "WARNING")
        messagebox.showerror("Build", f"Build {DEV_REPOS[kind]['label']} échoué :\n{detail}", parent=self)

    def _dev_publish(self, kind: str) -> None:
        if not offline.guard("Console Dev publication"):
            messagebox.showinfo(
                "Mode hors ligne",
                "Mode hors ligne actif : aucune publication réseau n'a été effectuée.",
                parent=self,
            )
            return
        if self.dev_busy:
            messagebox.showinfo("Occupé", "Une opération console dev est déjà en cours.", parent=self)
            return
        spec = DEV_REPOS[kind]
        artifact = spec["artifact"]
        if not artifact.is_file():
            messagebox.showerror(
                "Publication", f"Artefact introuvable :\n{artifact}\nLance d'abord le build.",
                parent=self,
            )
            return
        version_var = self.dev_pc_next_var if kind == "pc" else self.dev_android_next_var
        version = str(version_var.get() or "").strip()
        if not _dev_semver_ok(version):
            messagebox.showerror("Publication", "Version stable X.Y.Z invalide.", parent=self)
            return
        if not messagebox.askyesno(
            f"Publier {spec['label']}",
            f"Release STABLE v{version} — dépôt ID {spec['id']}.\n"
            f"Fichier : {artifact.name} ({utils.format_size(artifact.stat().st_size)}).\n\n"
            "prerelease=false, draft=false. Aucune bêta.\n"
            "Le token GitHub n'est ni affiché ni enregistré.\n\n"
            "Publier maintenant ?",
            parent=self,
        ):
            log(f"Console dev : publication {spec['label']} annulée avant appel.")
            return
        self.dev_busy = True
        self._dev_set_progress(1, f"Publication {spec['label']} : préparation…")

        def worker() -> None:
            try:
                token = _dev_github_token()
                payload = {
                    "tag_name": f"v{version}",
                    "name": f"The Golden Clean {spec['label']} v{version}",
                    "body": (
                        f"Version stable {version} — The Golden Clean {spec['label']}.\n"
                        "Aucune fonctionnalité système désactivée."
                    ),
                    "draft": False,
                    "prerelease": False,
                    "make_latest": "true",
                }
                release = _dev_create_release(spec["id"], spec["repo"], token, payload)
                release_id = release.get("id")
                if not release_id:
                    raise RuntimeError("Réponse GitHub sans identifiant de release.")
                def upload_asset(local: Path) -> dict:
                    encoded = urllib.parse.quote(local.name)
                    primary = (
                        f"https://uploads.github.com/repositories/{spec['id']}/releases/"
                        f"{release_id}/assets?name={encoded}"
                    )

                    def progress(value: int) -> None:
                        self.after(
                            0,
                            lambda p=value: self._dev_set_progress(
                                p, f"Upload {local.name}…"
                            ),
                        )

                    try:
                        return _dev_upload_asset(primary, token, local, progress)
                    except Exception as exc:
                        detail = str(exc)
                        if "404" not in detail and "301" not in detail:
                            raise
                        fallback = str(release.get("upload_url") or "")
                        if "{?name,label}" in fallback:
                            fallback = fallback.replace("{?name,label}", f"?name={encoded}")
                        elif "?" not in fallback:
                            fallback += f"?name={encoded}"
                        if not fallback.startswith("http"):
                            raise RuntimeError(
                                "Aucune URL d'upload valide renvoyée par GitHub."
                            ) from None
                        return _dev_upload_asset(fallback, token, local, progress)

                uploaded = upload_asset(artifact)
                # 5.6.0 — signatures détachées et clé publique si elles sont
                # réellement présentes à côté de l'artefact (jamais inventées).
                for companion in (
                    artifact.with_name(artifact.name + ".asc"),
                    artifact.parent / "TheGoldenClean-public-key.asc",
                ):
                    if companion.is_file() and companion != artifact:
                        upload_asset(companion)
                        log(f"Console dev : asset {companion.name} uploadé.")
                    else:
                        log(f"Console dev : asset {companion.name} absent, non uploadé.")
                page = str(release.get("html_url") or f"https://github.com/{spec['repo']}/releases/latest")
                direct = str(uploaded.get("browser_download_url") or "")
                self.after(0, lambda: self._dev_publish_done(kind, page, direct))
            except Exception as exc:
                self.after(0, lambda e=exc: self._dev_publish_failed(kind, str(e)))

        threading.Thread(target=worker, daemon=True, name=f"tgc-publish-{kind}").start()

    def _dev_publish_done(self, kind: str, page: str, direct: str) -> None:
        self.dev_busy = False
        self.dev_release_links[kind] = {"page": page, "direct": direct}
        self._dev_set_progress(100, f"Publication {DEV_REPOS[kind]['label']} terminée.")
        self._dev_refresh_links()
        log(f"Console dev : publication {DEV_REPOS[kind]['label']} réussie — {page} | {direct}")
        messagebox.showinfo(
            "Publication",
            f"Release stable publiée.\n\nPage GitHub :\n{page}\n\nLien direct :\n{direct or '—'}",
            parent=self,
        )

    def _dev_publish_failed(self, kind: str, detail: str) -> None:
        self.dev_busy = False
        self._dev_set_progress(None, f"Publication {DEV_REPOS[kind]['label']} échouée.")
        log(f"Console dev : publication {DEV_REPOS[kind]['label']} échouée ({detail[:300]}).", "WARNING")
        messagebox.showerror(
            "Publication", f"Publication {DEV_REPOS[kind]['label']} impossible :\n{detail}", parent=self
        )

    def _dev_copy_link(self, kind: str) -> None:
        direct = self.dev_release_links.get(kind, {}).get("direct", "")
        if not direct:
            return
        self.clipboard_clear()
        self.clipboard_append(direct)
        log(f"Console dev : lien direct {DEV_REPOS[kind]['label']} copié.")

    def _dev_open_github(self, kind: str) -> None:
        url = f"https://github.com/{DEV_REPOS[kind]['repo']}/releases/latest"
        webbrowser.open_new_tab(url)
        log(f"Console dev : ouverture GitHub {DEV_REPOS[kind]['label']} — {url}")

    def _dev_sign_asset(self) -> None:
        """Signature manuelle d'un asset : aucune clé n'est générée ici."""
        if self.dev_busy:
            messagebox.showinfo("Occupé", "Une opération console dev est déjà en cours.", parent=self)
            return
        if not release_signing.is_available():
            messagebox.showwarning(
                "Signature GPG",
                "GnuPG (gpg.exe) est introuvable. Installe GnuPG puis relance "
                "l'application pour signer un asset.",
                parent=self,
            )
            log("Console dev : signature impossible, gpg absent.", "WARNING")
            return
        chosen = filedialog.askopenfilename(
            title="Choisir l'asset de release à signer",
            filetypes=[("Assets de release", "*.exe *.apk *.msi *.zip")],
            parent=self,
        )
        if not chosen:
            return
        asset = Path(chosen).expanduser()
        overwrite = False
        if asset.with_name(asset.name + ".asc").exists():
            if not messagebox.askyesno(
                "Signature existante",
                "Une signature .asc existe déjà pour cet asset. La remplacer ?",
                parent=self,
            ):
                return
            overwrite = True
        self.dev_busy = True
        self._dev_set_progress(1, "Signature GPG : préparation…")

        def worker() -> None:
            try:
                signature = release_signing.sign_asset(asset, overwrite=overwrite)
            except Exception as exc:
                self.after(0, lambda detail=str(exc): self._dev_sign_failed(detail))
                return
            self.after(0, lambda target=signature: self._dev_sign_done(target))

        threading.Thread(target=worker, daemon=True, name="tgc-gpg-sign").start()

    def _dev_sign_done(self, signature: Path) -> None:
        self.dev_busy = False
        self._dev_set_progress(100, "Signature GPG terminée.")
        log(f"Console dev : signature créée — {signature.name}.")
        messagebox.showinfo(
            "Signature GPG",
            f"Signature détachée créée :\n{signature}\n\n"
            "Aucune clé privée n'a été affichée ni enregistrée par l'application.",
            parent=self,
        )

    def _dev_sign_failed(self, detail: str) -> None:
        self.dev_busy = False
        self._dev_set_progress(None, "Signature GPG échouée.")
        log(f"Console dev : signature GPG échouée ({detail[:200]}).", "WARNING")
        messagebox.showerror("Signature GPG", f"Signature impossible :\n{detail}", parent=self)

    def _build_dev(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=24, pady=12)
        scroll.grid_columnconfigure(0, weight=1)

        def card(title: str, description: str) -> ctk.CTkFrame:
            frame = ctk.CTkFrame(
                scroll, fg_color=COLORS["panel"], corner_radius=16,
                border_width=1, border_color=COLORS["border"],
            )
            frame.pack(fill="x", pady=(0, 14))
            frame.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                frame, text=title, font=FONT_H2, text_color=COLORS["text"]
            ).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 4))
            ctk.CTkLabel(
                frame, text=description, font=FONT_SMALL,
                text_color=COLORS["text_muted"], justify="left", anchor="w",
            ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 10))
            return frame

        # 1) Surveillance temps réel + git en lecture seule
        watch = card(
            "SURVEILLANCE EN TEMPS RÉEL",
            "PC et Flutter : mtimes et tailles relus toutes les 2 s. "
            "build, dist, .git, __pycache__, .dart_tool, .idea, *.spec et exécutables exclus.",
        )
        self.dev_watch_count = ctk.CTkLabel(
            watch, text="", font=FONT_SMALL, text_color=COLORS["accent"], anchor="w"
        )
        self.dev_watch_count.grid(row=2, column=0, sticky="w", padx=18, pady=(0, 6))
        self.dev_change_list = ModernList(
            watch,
            columns=[
                {"key": "etat", "label": "ÉTAT", "width": 78, "font": FONT_SMALL},
                {"key": "projet", "label": "PROJET", "width": 64, "font": FONT_SMALL},
                {"key": "size", "label": "TAILLE", "width": 84, "font": FONT_SMALL},
                {"key": "time", "label": "HEURE", "width": 68, "font": FONT_SMALL},
                {"key": "path", "label": "CHEMIN (RELATIF AU PROJET)", "font": FONT_SMALL},
            ],
            row_height=28, height=170,
        )
        self.dev_change_list.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 10))
        git_row = ctk.CTkFrame(watch, fg_color="transparent")
        git_row.grid(row=4, column=0, sticky="ew", padx=12, pady=(0, 12))
        git_row.grid_columnconfigure((0, 1), weight=1)
        self.dev_git_pc = ctk.CTkTextbox(
            git_row, height=110, font=FONT_MONO, fg_color=COLORS["bg"],
            text_color=COLORS["text_muted"],
        )
        self.dev_git_pc.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.dev_git_android = ctk.CTkTextbox(
            git_row, height=110, font=FONT_MONO, fg_color=COLORS["bg"],
            text_color=COLORS["text_muted"],
        )
        self.dev_git_android.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        ctk.CTkButton(
            watch, text="ACTUALISER GIT (LECTURE SEULE)", height=34, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=self._dev_refresh_git,
        ).grid(row=5, column=0, sticky="w", padx=18, pady=(0, 14))

        # 2) Versions
        versions = card(
            "VERSIONS",
            "Versions lues dans les fichiers source. Proposition X.Y.Z stable uniquement "
            "(pas de bêta). Sauvegarde avant écriture ; README.md jamais touché.",
        )
        self.dev_pc_versions = ctk.CTkLabel(
            versions, text="", font=FONT_MONO, text_color=COLORS["text_muted"], anchor="w"
        )
        self.dev_pc_versions.grid(row=2, column=0, sticky="w", padx=18, pady=(0, 6))
        self.dev_android_versions = ctk.CTkLabel(
            versions, text="", font=FONT_MONO, text_color=COLORS["text_muted"], anchor="w"
        )
        self.dev_android_versions.grid(row=3, column=0, sticky="w", padx=18, pady=(0, 10))
        version_row = ctk.CTkFrame(versions, fg_color="transparent")
        version_row.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 10))
        self.dev_pc_next_var = ctk.StringVar(value="")
        self.dev_android_next_var = ctk.StringVar(value="")
        ctk.CTkLabel(
            version_row, text="PC", font=FONT_SMALL, text_color=COLORS["text_muted"]
        ).pack(side="left")
        ctk.CTkEntry(
            version_row, textvariable=self.dev_pc_next_var, width=110, height=34,
            font=FONT_SMALL, placeholder_text="5.9.0",
        ).pack(side="left", padx=(6, 14))
        ctk.CTkLabel(
            version_row, text="ANDROID", font=FONT_SMALL, text_color=COLORS["text_muted"]
        ).pack(side="left")
        ctk.CTkEntry(
            version_row, textvariable=self.dev_android_next_var, width=110, height=34,
            font=FONT_SMALL, placeholder_text="3.9.0",
        ).pack(side="left", padx=(6, 14))
        ctk.CTkButton(
            version_row, text="APPLIQUER", height=34, width=130, font=FONT_SMALL,
            fg_color=COLORS["accent"], hover_color=tint(COLORS["accent"], 0.8),
            text_color=COLORS["bg"], command=self._dev_apply_versions,
        ).pack(side="left")

        # 3) Préparation des releases
        builds = card(
            "PRÉPARER RELEASE",
            "build.bat (PC) et flutter build apk --release (Android). "
            "La barre affiche le pourcentage réellement lu dans la sortie des outils.",
        )
        build_row = ctk.CTkFrame(builds, fg_color="transparent")
        build_row.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 10))
        ctk.CTkButton(
            build_row, text="BUILD PC", height=36, width=150, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=lambda: self._dev_build("pc"),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            build_row, text="BUILD ANDROID (APK)", height=36, width=190, font=FONT_SMALL,
            fg_color=COLORS["panel_light"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["text"],
            command=lambda: self._dev_build("android"),
        ).pack(side="left")
        self.dev_progress = ctk.CTkProgressBar(
            builds, height=12, progress_color=COLORS["accent"], fg_color=COLORS["border"]
        )
        self.dev_progress.set(0)
        self.dev_progress.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 6))
        self.dev_status = ctk.CTkLabel(
            builds, text=" prêt.", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.dev_status.grid(row=4, column=0, sticky="w", padx=18, pady=(0, 8))
        self.dev_artifact_pc = ctk.CTkLabel(
            builds, text="", font=FONT_SMALL, text_color=COLORS["text_muted"], anchor="w"
        )
        self.dev_artifact_pc.grid(row=5, column=0, sticky="w", padx=18, pady=(0, 4))
        self.dev_artifact_android = ctk.CTkLabel(
            builds, text="", font=FONT_SMALL, text_color=COLORS["text_muted"], anchor="w"
        )
        self.dev_artifact_android.grid(row=6, column=0, sticky="w", padx=18, pady=(0, 12))

        # 4) Publication (confirmation explicite, stable uniquement)
        publish = card(
            "PUBLIER (STABLE UNIQUEMENT)",
            "PAT récupéré uniquement via git credential fill, jamais affiché ni écrit. "
            "Repositories ID : PC 1475274218 · Android 1475116472. "
            "prerelease=false, draft=false.",
        )
        publish_row = ctk.CTkFrame(publish, fg_color="transparent")
        publish_row.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 8))
        for text, command, color in (
            ("PUBLIER PC", lambda: self._dev_publish("pc"), COLORS["accent"]),
            ("PUBLIER ANDROID", lambda: self._dev_publish("android"), COLORS["green"]),
            ("GITHUB PC", lambda: self._dev_open_github("pc"), COLORS["info"]),
            ("GITHUB ANDROID", lambda: self._dev_open_github("android"), COLORS["info"]),
        ):
            ctk.CTkButton(
                publish_row, text=text, height=36, font=FONT_SMALL,
                fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=color, command=command,
            ).pack(side="left", padx=(0, 8))
        for key, label in (("pc", "PC"), ("android", "ANDROID")):
            row = publish.grid_size()[1]
            ctk.CTkLabel(
                publish, text=f"{label} — PAGE GITHUB", font=FONT_SMALL,
                text_color=COLORS["text_muted"], anchor="w",
            ).grid(row=row, column=0, sticky="w", padx=18, pady=(4, 0))
            page = ctk.CTkLabel(
                publish, text="—", font=FONT_SMALL,
                text_color=COLORS["text"], anchor="w", wraplength=620,
            )
            page.grid(row=row + 1, column=0, sticky="w", padx=18)
            setattr(self, f"dev_link_page_{key}", page)
            direct = ctk.CTkLabel(
                publish, text="—", font=FONT_SMALL,
                text_color=COLORS["accent"], anchor="w", wraplength=620,
            )
            direct.grid(row=row + 2, column=0, sticky="w", padx=18)
            setattr(self, f"dev_link_direct_{key}", direct)
            copy_button = ctk.CTkButton(
                publish, text=f"COPIER LIEN DIRECT {label}", height=34, width=210,
                font=FONT_SMALL, fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["text"],
                state="disabled", command=lambda k=key: self._dev_copy_link(k),
            )
            copy_button.grid(row=row + 3, column=0, sticky="w", padx=18, pady=(0, 12))
            setattr(self, f"dev_copy_{key}", copy_button)

        # 5) Signature GPG des releases (manuelle, valeurs publiques seulement)
        signing = card(
            "SIGNATURE GPG (RELEASES)",
            "Signature détachée .asc d'un asset choisi. La clé privée reste dans le "
            "homedir dédié et n'est jamais affichée. Vérification auto = taille + SHA-256.",
        )
        ctk.CTkLabel(
            signing, text=f"Empreinte publique : {config.GPG_FINGERPRINT}",
            font=FONT_MONO_MID, text_color=COLORS["accent"], wraplength=620, anchor="w",
        ).grid(row=2, column=0, sticky="w", padx=18, pady=(0, 4))
        ctk.CTkLabel(
            signing, text=f"Clé publique : {config.GPG_PUBLIC_KEY_URL}",
            font=FONT_SMALL, text_color=COLORS["text_muted"], wraplength=620, anchor="w",
        ).grid(row=3, column=0, sticky="w", padx=18, pady=(0, 4))
        self.dev_gpg_status = ctk.CTkLabel(
            signing,
            text=(
                "GnuPG détecté : OUI" if release_signing.is_available()
                else "GnuPG détecté : NON — signature impossible sans GnuPG."
            ),
            font=FONT_SMALL,
            text_color=COLORS["green"] if release_signing.is_available() else COLORS["warning"],
            anchor="w",
        )
        self.dev_gpg_status.grid(row=4, column=0, sticky="w", padx=18, pady=(0, 8))
        sign_row = ctk.CTkFrame(signing, fg_color="transparent")
        sign_row.grid(row=5, column=0, sticky="w", padx=18, pady=(0, 14))
        for text, command in (
            ("SIGNER L'ASSET", self._dev_sign_asset),
            ("VOIR LA CLÉ", self._open_public_key),
            ("COPIER L'EMPREINTE", self._copy_gpg_fingerprint),
        ):
            ctk.CTkButton(
                sign_row, text=text, height=36, font=FONT_SMALL,
                fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["text"],
                command=command,
            ).pack(side="left", padx=(0, 8))

        self._dev_refresh_versions()
        self._dev_render_changes()
        for attribute in ("dev_git_pc", "dev_git_android"):
            box = getattr(self, attribute, None)
            if self._alive(box):
                box.configure(state="normal")
                box.delete("1.0", "end")
                box.insert("1.0", "Lecture git différée : ouvre l'onglet Console Dev.")
                box.configure(state="disabled")
        self._dev_refresh_links()

        # 6) Comparateur de versions : deux releases réelles, côte à côte.
        releases = card(
            "COMPARATEUR DE VERSIONS",
            "Deux dernières releases stables lues via l'API GitHub utilisée par "
            "l'updater. Tag, date, taille, SHA-256, notes et lien direct. "
            "Aucune donnée calculée ni inventée ; écran vide si le réseau échoue.",
        )
        releases.grid_columnconfigure((0, 1), weight=1)
        compare_row = ctk.CTkFrame(releases, fg_color="transparent")
        compare_row.grid(row=2, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 8))
        self.release_compare_button = ctk.CTkButton(
            compare_row, text=tr("COMPARER LES VERSIONS"), height=34, font=FONT_SMALL,
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["bg"], anchor=rtl_anchor(),
            command=self._refresh_release_compare,
        )
        self.release_compare_button.pack(side="left", padx=(0, 10))
        self.release_compare_status = ctk.CTkLabel(
            compare_row, text="", font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.release_compare_status.pack(side="left")
        self.release_compare_boxes: dict[int, ctk.CTkTextbox] = {}
        self.release_compare_links: dict[int, ctk.CTkButton] = {}
        for index in range(config.MAX_RELEASE_COMPARE):
            column = 0 if index == 0 else 1
            frame = ctk.CTkFrame(
                releases, fg_color=COLORS["bg"], corner_radius=12,
                border_width=1, border_color=COLORS["border"],
            )
            frame.grid(
                row=3, column=column, sticky="nsew",
                padx=(18 if column == 0 else 8, 8 if column == 0 else 18),
                pady=(0, 6),
            )
            frame.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                frame,
                text=tr("RELEASE 1" if index == 0 else "RELEASE 2"),
                font=FONT_H3, text_color=COLORS["accent"], anchor="w",
            ).grid(row=0, column=0, sticky="w", padx=10, pady=(8, 2))
            box = ctk.CTkTextbox(
                frame, height=210, font=FONT_SMALL,
                fg_color=COLORS["panel"], text_color=COLORS["text"],
                border_width=1, border_color=COLORS["border"],
            )
            box.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 6))
            box.configure(state="disabled")
            self.release_compare_boxes[index] = box
            link = ctk.CTkButton(
                frame, text=tr("OUVRIR LE LIEN DIRECT"), height=30, font=FONT_SMALL,
                fg_color=COLORS["panel_light"], border_width=1,
                border_color=COLORS["border"], text_color=COLORS["accent"],
                state="disabled", anchor=rtl_anchor(),
                command=lambda value=index: self._open_release_link(value),
            )
            link.grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 10))
            self.release_compare_links[index] = link
        self._finish_release_compare([], self.release_compare_generation)

    def _set_update_button_state(self, busy: bool) -> None:
        button = getattr(self, "update_button", None)
        if self._alive(button):
            button.configure(state="disabled" if busy else "normal")

    def _check_updates(self, explicit: bool = False) -> None:
        """Vérification GitHub en arrière-plan, avec verrou anti-doublon.

        Au démarrage (``explicit=False``), le mode hors ligne bloque l'appel
        avant toute requête. Depuis le bouton À propos (``explicit=True``), un
        avertissement clair est affiché puis la vérification est autorisée.
        """
        self.update_check_timer = None
        if self.offline_mode:
            if not explicit:
                log("Mise à jour : vérification automatique bloquée par le mode hors ligne.")
                return
            messagebox.showwarning(
                "Mode hors ligne — vérification explicite",
                offline.WARNING_MESSAGE,
                parent=self,
            )
            log("Mise à jour : vérification explicite acceptée malgré le mode hors ligne.", "WARNING")
        if self.update_check_busy or self.update_busy:
            log("Mise à jour : vérification déjà en cours, ignorée.")
            return
        self.update_check_busy = True
        self._set_update_button_state(True)

        def worker() -> None:
            try:
                release = updater.check_latest(explicit=explicit)
            except Exception as exc:
                log(f"Mise à jour : vérification impossible ({exc})", "WARNING")
                release = None
            try:
                self.after(0, lambda: self._offer_update(release))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True, name="tgc-updater").start()

    def _offer_update(self, release: dict | None) -> None:
        """Consentement explicite avant tout téléchargement (jamais automatique)."""
        self.update_check_busy = False
        self._set_update_button_state(False)
        if not release:
            log("Mise à jour : aucune nouvelle version stable disponible.")
            return
        self._sound(sound.SOUND_UPDATE)
        if self.update_busy:
            log("Mise à jour : opération déjà en cours, ignorée.")
            return
        digest = str(release.get("sha256") or "")
        detail = (
            f"Version stable {release['version']} disponible.\n"
            f"Taille : {utils.format_size(int(release.get('size') or 0))}\n"
            f"SHA-256 : {digest[:16]}…\n\n"
            "Vérification automatique : taille + SHA-256 (HTTPS).\n"
            "Télécharger l'installateur maintenant ?"
        )
        if not messagebox.askyesno("Mise à jour disponible", detail, parent=self):
            log(f"Mise à jour {release['version']} refusée par l'utilisateur.")
            return
        self.update_busy = True
        self._set_update_button_state(True)
        log(f"Mise à jour : version {release['version']} acceptée, téléchargement.")

        def worker() -> None:
            try:
                # L'utilisateur vient de donner son consentement explicite au
                # téléchargement : l'avertissement hors ligne a déjà été affiché.
                path = updater.download_release(release, explicit=True)
            except Exception as exc:
                try:
                    self.after(
                        0,
                        lambda: (
                            setattr(self, "update_busy", False),
                            self._set_update_button_state(False),
                            log(f"Mise à jour refusée : {exc}", "WARNING"),
                        ),
                    )
                except Exception:
                    pass
                return
            try:
                self.after(0, lambda: self._offer_install(path, release))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True, name="tgc-download").start()

    def _offer_install(self, path: Path, release: dict) -> None:
        """Deuxième accord explicite avant l'élévation UAC."""
        if not messagebox.askyesno(
            "Installer la mise à jour",
            f"Installateur vérifié : {path.name}\n"
            f"Version {release.get('version', '')} · taille + SHA-256 OK.\n\n"
            "L'installation demandera les droits administrateur (UAC).\n"
            "L'application se fermera si l'installation démarre.\n\n"
            "Installer maintenant ?",
            parent=self,
        ):
            self.update_busy = False
            self._set_update_button_state(False)
            log("Mise à jour : installation refusée après téléchargement.")
            return
        self._launch_update(path, release)

    def _launch_update(self, path: Path, release: dict | None = None) -> None:
        log(f"Mise à jour : installateur prêt ({path}).")
        self._record_permission(
            permission_log.EVENT_UAC, "Élévation UAC (mise à jour)",
            f"{path.name} · version {str((release or {}).get('version', '') or 'inconnue')}",
            permission_log.STATUS_REQUEST,
        )
        if updater.launch_installer(path, release):
            log("Mise à jour : installation lancée (UAC), fermeture de l'app.")
            self.after(400, self._close_after_update)
        else:
            self.update_busy = False
            self._set_update_button_state(False)
            log(f"Mise à jour : lancement impossible ({path}).")

    def _close_after_update(self) -> None:
        if self._alive(self):
            self._on_close()


def run() -> None:
    app = TheGoldenCleanApp()
    app.mainloop()
