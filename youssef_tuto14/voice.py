"""Commandes vocales locales — reconnaissance ponctuelle, jamais continue.

Sur Windows, la reconnaissance utilise ``System.Speech`` chargé depuis
PowerShell via ``Add-Type -AssemblyName System.Speech``. Un clic lance UNE
phrase (``Recognize`` avec délai), puis le processus est fermé : aucun
microphone actif en arrière-plan, aucun audio envoyé en ligne, aucune
télémétrie. Le parseur FR ne reconnaît que quatre commandes simples ; toute
commande de nettoyage passe par un résumé exact et une confirmation explicite
dans l'interface avant la moindre action.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import unicodedata

from . import config
from .utils import log

# Script FIXE : aucune entrée utilisateur n'est jamais interpolée dans PowerShell.
_PROBE_SCRIPT = (
    "Add-Type -AssemblyName System.Speech; "
    "if ([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers().Count -gt 0) "
    "{ Write-Output 'OK' } else { Write-Output 'NO' }"
)
_LISTEN_SCRIPT = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$engines = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
if ($engines.Count -eq 0) { throw 'Aucun moteur de reconnaissance vocale installé' }
$chosen = $engines | Where-Object { $_.Culture.Name -like 'fr-*' } | Select-Object -First 1
if ($null -eq $chosen) { $chosen = $engines[0] }
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($chosen)
try {
  $choices = New-Object System.Speech.Recognition.Choices
  foreach ($phrase in @('analyser', 'nettoyer le cache', 'lister les tâches', 'arrêter')) {
    $choices.Add($phrase) | Out-Null
  }
  $engine.LoadGrammar((New-Object System.Speech.Recognition.Grammar($choices)))
  $engine.SetInputToDefaultAudioDevice()
  $result = $engine.Recognize([TimeSpan]::FromSeconds(8))
  if ($null -eq $result) { Write-Output '' } else { Write-Output $result.Text }
} finally {
  $engine.Dispose()
}
"""
_available_cache: bool | None = None


def powershell_path() -> str:
    """Chemin de PowerShell, ou chaîne vide si absent."""
    for name in ("powershell.exe", "powershell"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def reset_availability_cache() -> None:
    """Force une nouvelle détection (utile après changement d'environnement)."""
    global _available_cache
    _available_cache = None


def recognition_available() -> bool:
    """Vrai seulement si System.Speech et un moteur vocal sont réellement présents."""
    global _available_cache
    if _available_cache is not None:
        return _available_cache
    if sys.platform != "win32" or not powershell_path():
        _available_cache = False
        return False
    try:
        completed = subprocess.run(
            [powershell_path(), "-NoProfile", "-NonInteractive", "-Command", _PROBE_SCRIPT],
            capture_output=True, text=True, timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        _available_cache = completed.returncode == 0 and "OK" in completed.stdout
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"Reconnaissance vocale indisponible : {exc}", "WARNING")
        _available_cache = False
    return _available_cache


def transcribe_once(timeout: int | None = None) -> tuple[str, str]:
    """Écoute UNE phrase ; retourne ``(texte, erreur)`` sans rien lancer d'autre."""
    shell = powershell_path()
    if not recognition_available() or not shell:
        return "", "System.Speech ou moteur vocal absent sur cet appareil."
    seconds = config.VOICE_TIMEOUT_SECONDS if timeout is None else max(1, int(timeout))
    try:
        completed = subprocess.run(
            [shell, "-NoProfile", "-NonInteractive", "-Command", _LISTEN_SCRIPT],
            capture_output=True, text=True, timeout=seconds + 4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return "", "Écoute expirée : aucune phrase reconnue."
    except (OSError, subprocess.SubprocessError) as exc:
        return "", f"Écoute impossible : {exc}"
    if completed.returncode != 0:
        detail = (completed.stderr or "erreur inconnue").strip().splitlines()
        return "", f"Reconnaissance impossible : {detail[-1] if detail else 'erreur inconnue'}"
    text = completed.stdout.strip()
    return text, ""


def normalize_text(raw) -> str:
    """Texte prononcé normalisé (sans accents, ni ponctuation)."""
    text = unicodedata.normalize("NFKD", str(raw or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.lower().replace("œ", "oe").replace("æ", "ae")
    cleaned = "".join(char if char.isalnum() else " " for char in text)
    return " ".join(cleaned.split())


def parse_command(raw) -> dict:
    """Analyse FR bornée : analyser / nettoyer le cache / lister / arrêter."""
    heard = normalize_text(raw)
    if not heard:
        return {"action": "unknown", "heard": "", "detail": "aucune phrase reconnue"}
    if "arreter" in heard or "arrete" in heard or "stop" in heard:
        return {"action": "stop", "heard": heard, "detail": "arrêt de l'écoute"}
    if ("nettoyer" in heard or "nettoie" in heard) and (
        "cache" in heard or "temporaire" in heard or "temp" in heard
    ):
        return {"action": "clean_cache", "heard": heard, "detail": "nettoyage du cache"}
    if ("lister" in heard or "liste" in heard or "afficher" in heard) and (
        "tache" in heard or "taches" in heard
    ):
        return {"action": "list_tasks", "heard": heard, "detail": "liste des tâches"}
    if "analyser" in heard or "analyse" in heard or "scanner" in heard:
        return {"action": "analyze", "heard": heard, "detail": "analyse en lecture seule"}
    return {"action": "unknown", "heard": heard, "detail": "commande non reconnue"}


def cache_task_ids(tasks) -> list[str]:
    """Tâches de cache SÛRES (non administrateur, non caution) par leur nom réel."""
    result: list[str] = []
    for task in tasks or ():
        name = str(getattr(task, "name", "")).casefold()
        if "cache" not in name:
            continue
        if getattr(task, "requires_admin", False) or getattr(task, "caution", False):
            continue
        task_id = str(getattr(task, "id", ""))
        if task_id:
            result.append(task_id)
    return result


COMMAND_HELP = (
    "Commandes reconnues : « analyser », « nettoyer le cache », "
    "« lister les tâches », « arrêter ». "
    "Reconnaissance locale System.Speech : aucun son envoyé sur le réseau."
)
