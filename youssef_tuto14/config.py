"""Configuration globale de The Golden Clean.

Toutes les constantes de l'application sont centralisées ici.
La philosophie : ne jamais toucher aux fichiers système ni à la sécurité Windows.
"""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "The Golden Clean"
APP_TAGLINE = "The Golden Clean"
VERSION = "4.8.0"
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
CLEAN_HISTORY_FILE = APP_DATA / "clean_history.json"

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
APPEARANCE = "light"
COLOR_THEME = "blue"  # thème de base CustomTkinter ; palette TGC appliquée ci-dessous

# Palette "Or / Clair" : or premium, ivoire et accents doux.
COLORS = {
    "accent": "#B78000",          # or profond
    "accent_hover": "#966600",
    "green": "#4F9E86",           # vert sauge
    "purple": "#C8A227",          # doré
    "pink": "#D98C5F",            # cuivre doux
    "orange": "#D99A2B",
    "danger": "#C0554F",
    "danger_hover": "#A63F3A",
    "warning": "#D99A2B",
    "info": "#B08A3E",
    "bg": "#FAF6EA",             # ivoire clair
    "panel": "#FFFFFF",
    "panel_light": "#F5EDD8",
    "border": "#E3D3A8",
    "text": "#3A2E10",
    "text_muted": "#8C7A55",
}

# Palette "Or / Sombre" : charbon chaud, champagne et sauge lumineuse.
# Mêmes clés que COLORS : theme.apply_theme() remplace le contenu de COLORS
# par ce dictionnaire (les modules qui importent COLORS partagent l'objet).
DARK_COLORS = {
    "accent": "#E7B75A",          # or champagne (contraste sur fond sombre)
    "accent_hover": "#C99A3F",
    "green": "#7FC4A7",           # vert sauge clair
    "purple": "#D9B45C",          # doré
    "pink": "#E6A87E",            # cuivre doux
    "orange": "#E8B35C",
    "danger": "#E4837C",
    "danger_hover": "#C66760",
    "warning": "#E8B35C",
    "info": "#D2B478",
    "bg": "#17130C",              # charbon chaud
    "panel": "#221C12",
    "panel_light": "#2C2418",
    "border": "#4B3D22",
    "text": "#F6EBCF",
    "text_muted": "#B9A77F",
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
