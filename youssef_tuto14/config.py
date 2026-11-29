"""Configuration globale de The Golden Clean.

Toutes les constantes de l'application sont centralisées ici.
La philosophie : ne jamais toucher aux fichiers système ni à la sécurité Windows.
"""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "The Golden Clean"
APP_TAGLINE = "The Golden Clean"
VERSION = "5.9.0"
AUTHOR = "Youssef"

# Dépôt GitHub hébergeant les Releases de la version PC.
GITHUB_REPO = "yousseftuto14/the-golden-clean"

# ---------------------------------------------------------------------------
# Signature GPG des releases — valeurs PUBLIQUES uniquement (jamais de secret).
# L'empreinte et l'URL sont affichées dans À propos et la Console Dev.
# ---------------------------------------------------------------------------
GPG_FINGERPRINT = "DE5E0B8823480D26ED4573B877432C7527C78345"
GPG_KEY_UID = "The Golden Clean Release <releases@users.noreply.github.com>"
GPG_PUBLIC_KEY_URL = (
    "https://github.com/yousseftuto14/the-golden-clean/releases/download/"
    "v5.6.0/TheGoldenClean-public-key.asc"
)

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
SETTINGS_HISTORY_FILE = APP_DATA / "settings_history.json"
FAVORITES_FILE = APP_DATA / "favorite_tasks.json"
TASK_LABELS_FILE = APP_DATA / "task_labels.json"  # 5.8.0 — étiquettes locales
PERMISSION_HISTORY_FILE = APP_DATA / "permission_history.json"
CLEAN_HISTORY_FILE = APP_DATA / "clean_history.json"
# 5.9.0 — historique des suggestions : fichier distinct de clean_history.json.
SUGGESTION_HISTORY_FILE = APP_DATA / "suggestion_history.json"
REPAIR_BACKUP_DIR = BACKUP_DIR / "settings_repair"
PROFILES_FILE = APP_DATA / "profiles.json"
UPDATE_DIR = APP_DATA / "updates"
UPDATE_HISTORY_FILE = UPDATE_DIR / "history.json"
GPG_SIGNING_HOME = APP_DATA / "gpg-signing"

# Monitoring temps réel
HISTORY_LENGTH = 48          # points par courbe (moins = plus fluide)
SAMPLE_INTERVAL_MS = 800     # fréquence d'échantillonnage du service
UI_TICK_MS = 120             # animation des jauges (fluidité)
POLL_MS = 650                # lecture du snapshot par l'interface
STORAGE_MIN_FILE_MB = 25     # seuil d'affichage des gros fichiers

# Mode performance (rendu uniquement) : jamais le nettoyage ni le monitoring.
PERF_POLL_MS = 1200          # lecture du snapshot par l'interface
PERF_UI_TICK_MS = 250        # animation des jauges
PERF_SEARCH_DEBOUNCE_MS = 400  # debounce de la recherche de processus
PERF_WIDGET_MS = 1400        # rafraîchissement des widgets bureau
PERF_PAINT_SCALE = 2.5       # allonge le debounce des canvas
PERF_CHART_POINTS = 16       # points de courbes au lieu de 48
PERF_GRADIENT_STEPS = 6      # dégradés allégés au lieu de 40
STATS_DAYS = 30              # fenêtre des statistiques de nettoyage

# 5.5.0 — limites strictes des nouvelles vues (aucune borne implicite)
HEATMAP_MAX_FOLDERS = 40     # tuiles maximum de la carte thermique
HEATMAP_MAX_DEPTH = 2        # profondeur maximum du calcul de tailles
TREE_MAX_CHILDREN = 200      # entrées affichées par dossier de l'arborescence
TREE_MAX_FILES = 5000        # fichiers maximum pour une taille à la demande

# 5.6.0 — limites des mises à jour et du fond photo (aucune borne implicite)
MAX_UPDATE_BYTES = 300 * 1024 * 1024   # taille maximale d'un installateur téléchargé
MAX_PHOTO_BYTES = 12 * 1024 * 1024     # taille maximale d'une image de fond
PHOTO_SUFFIXES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
UPDATE_HISTORY_LIMIT = 50             # entrées conservées dans l'historique local

# 5.7.0 — favoris de nettoyage et journal des permissions (aucune borne implicite)
MAX_FAVORITE_TASKS = 200              # identifiants de tâches favoris conservés
PERMISSION_HISTORY_LIMIT = 400        # événements conservés dans le journal local
MAX_RELEASE_COMPARE = 2               # deux dernières releases affichées côte à côte

# 5.8.0 — étiquettes, suggestions et commande vocale (bornes explicites)
MAX_LABELLED_KEYS = 100               # tâches/catégories personnalisées au maximum
MAX_LABEL_CHARS = 60                  # caractères d'un libellé personnalisé
SUGGESTION_COUNT = 3                  # suggestions affichées, sans action automatique
FREE_SPACE_LOW_RATIO = 0.10           # seuil d'espace libre signalé (dix pour cent)
FREE_SPACE_LOW_BYTES = 5 * 1024**3    # et cinq Gio, pour les gros disques
VOICE_TIMEOUT_SECONDS = 12            # une seule phrase, jamais d'écoute continue

# 5.9.0 — arrêt d'urgence, historique des suggestions, hors ligne, réparation
SUGGESTION_HISTORY_LIMIT = 400         # événements accepté/ignoré conservés localement
MODULE_MAP_COLUMNS = 4                # colonnes de la grille des 34 tâches
REPAIR_BACKUP_KEEP = 20               # dossiers de sauvegarde de réparation conservés



def ensure_app_dirs() -> None:
    """Crée les dossiers de l'application (idempotent)."""
    for folder in (APP_DATA, BACKUP_DIR, STARTUP_BACKUP_DIR, UPDATE_DIR):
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

# Palette "Bleu Nuit" : fond profond, panneaux bleu acier, accents dorés.
# Mêmes clés que COLORS : theme.apply_theme() remplace le contenu de COLORS.
NIGHT_COLORS = {
    "accent": "#E3BA55",          # or champagne sur fond profond
    "accent_hover": "#C9A227",    # or profond
    "green": "#5E9E86",           # vert sauge
    "purple": "#C9A227",          # doré
    "pink": "#D7A98C",            # cuivre doux
    "orange": "#E3BA55",
    "danger": "#E88880",
    "danger_hover": "#C96A62",
    "warning": "#E3BA55",
    "info": "#AFC5E8",
    "bg": "#0B1220",              # fond profond
    "panel": "#121E33",           # panneaux
    "panel_light": "#1A2A45",
    "border": "#2A3B5C",
    "text": "#EAF1FF",
    "text_muted": "#9FB3D9",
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
}
