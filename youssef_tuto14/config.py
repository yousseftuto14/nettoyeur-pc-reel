"""Configuration globale de The Golden Clean.

Toutes les constantes de l'application sont centralisées ici.
La philosophie : ne jamais toucher aux fichiers système ni à la sécurité Windows.
"""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "The Golden Clean"
APP_TAGLINE = "The Golden Clean"
VERSION = "4.6.0"
AUTHOR = "Youssef"

# Dépôt GitHub hébergeant les Releases de la version PC.
GITHUB_REPO = "yousseftuto14/the-golden-clean"

# ---------------------------------------------------------------------------
# Dossiers de travail de l'application (dans %APPDATA%, jamais dans System32)
# ---------------------------------------------------------------------------
APP_DATA = Path(os.environ.get("APPDATA", Path.home())) / "The Golden Clean"
BACKUP_DIR = APP_DATA / "backups"
STARTUP_BACKUP_DIR = BACKUP_DIR / "startup"
LOG_FILE = APP_DATA / "the_golden_clean.log"
STATE_FILE = APP_DATA / "startup_state.json"
WHITELIST_FILE = APP_DATA / "protected_apps.json"
WIDGETS_FILE = APP_DATA / "widgets.json"
SETTINGS_FILE = APP_DATA / "settings.json"

# Monitoring temps réel
HISTORY_LENGTH = 48          # points par courbe (moins = plus fluide)
SAMPLE_INTERVAL_MS = 800     # fréquence d'échantillonnage du service
UI_TICK_MS = 120             # animation des jauges (fluidité)
POLL_MS = 650                # lecture du snapshot par l'interface
STORAGE_MIN_FILE_MB = 25     # seuil d'affichage des gros fichiers



def ensure_app_dirs() -> None:
    """Crée les dossiers de l'application (idempotent)."""
    for folder in (APP_DATA, BACKUP_DIR, STARTUP_BACKUP_DIR):
        folder.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Thème / interface
# ---------------------------------------------------------------------------
APPEARANCE = "dark"
COLOR_THEME = "blue"

# Palette "Aurore" : mauve profond, vert menthe, cyan lacté — fond type Samsung.
COLORS = {
    "accent": "#C39BFF",          # mauve / violet lumineux
    "accent_hover": "#A97BFF",
    "green": "#6BF0B4",           # vert menthe
    "purple": "#E0B8FF",
    "pink": "#FF9BCB",
    "orange": "#FFCC7A",
    "danger": "#FF7A93",
    "danger_hover": "#E85D78",
    "warning": "#FFCC7A",
    "info": "#8FB8FF",
    "bg": "#090713",             # violet nuit très profond
    "panel": "#15102A",
    "panel_light": "#1F1838",
    "border": "#382B5C",
    "text": "#F5F0FF",
    "text_muted": "#A99CC6",
}

# ---------------------------------------------------------------------------
# SÉCURITÉ — listes de protection
# ---------------------------------------------------------------------------
# Fragments de chemins qui ne doivent JAMAIS être nettoyés, quoi qu'il arrive.
FORBIDDEN_PATH_PARTS = (
    "system32",
    "syswow64",
    "winsxs",
    "windows\\servicing",
    "windows\\security",
    "windows\\boot",
    "windows\\recovery",
    "windows\\systemapps",
    "windows\\inf",
    "windows\\installer",
    "program files\\windows defender",
    "windows defender",
    "fontcache",  # évite de casser le rendu des polices
)

# Mots-clés interdisant la désactivation d'une entrée de démarrage.
PROTECTED_STARTUP_KEYWORDS = (
    "defender",
    "msascui",
    "securityhealth",
    "securityhealthsystray",
    "antivirus",
    "antimalware",
    "microsoft defender",
    "windows security",
    "firewall",
    "mpcmdrun",
    "msmpeng",
    "norton",
    "kaspersky",
    "avast",
    "avg",
    "bitdefender",
    "eset",
    "mcafee",
    "sophos",
    "trend micro",
)

# Processus critiques qu'on ne termine jamais (risque de rendre Windows instable).
PROTECTED_PROCESS_NAMES = {
    "system",
    "system idle process",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "lsaiso.exe",
    "winlogon.exe",
    "svchost.exe",
    "fontdrvhost.exe",
    "dwm.exe",
    "sihost.exe",
    "ctfmon.exe",
    "taskhostw.exe",
    "runtimebroker.exe",
    "searchindexer.exe",
    "explorer.exe",
    "msmpeng.exe",
    "nissrv.exe",
    "securityhealthservice.exe",
    "securityhealthsystray.exe",
    "msascui.exe",
    "audiodg.exe",
    "conhost.exe",
    "applicationframehost.exe",
    "shellexperiencehost.exe",
    "startmenuexperiencehost.exe",
    "searchhost.exe",
    "textinputhost.exe",
    "lockapp.exe",
    "logonui.exe",
    "userinit.exe",
    "winlogon.exe",
}
