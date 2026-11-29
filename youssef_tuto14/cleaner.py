"""Moteur de nettoyage sûr.

Règles appliquées partout :
  * uniquement des dossiers de cache / temporaires connus (whitelist) ;
  * garde-fou is_path_safe() sur chaque cible avant suppression ;
  * les fichiers verrouillés sont ignorés, jamais forcés ;
  * aucune commande ne désactive la sécurité Windows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import clean_history, utils
from .utils import log


@dataclass
class CleaningTask:
    id: str
    name: str
    description: str
    category: str
    icon: str
    requires_admin: bool = False
    caution: bool = False
    enabled_by_default: bool = True
    paths: list[str] = field(default_factory=list)
    commands: list[list[str]] = field(default_factory=list)
    recycle_bin: bool = False


@dataclass
class CleaningResult:
    task_id: str
    task_name: str
    freed_bytes: int = 0
    deleted_count: int = 0
    skipped_count: int = 0
    commands_ok: int = 0
    errors: list[str] = field(default_factory=list)
    details: str = ""
    cancelled: bool = False
    irreversible_note: str = ""


def get_tasks() -> list[CleaningTask]:
    """Retourne la liste des tâches de nettoyage disponibles."""
    return [
        CleaningTask(
            id="temp_user",
            name="Fichiers temporaires utilisateur",
            description="Vide %LOCALAPPDATA%\\Temp (fichiers verrouillés ignorés).",
            category="Quotidien",
            icon="🧹",
            paths=["%LOCALAPPDATA%\\Temp"],
        ),
        CleaningTask(
            id="temp_windows",
            name="Fichiers temporaires Windows",
            description="Vide C:\\Windows\\Temp. Nécessite les droits admin.",
            category="Quotidien",
            icon="🗑️",
            requires_admin=True,
            paths=["%WINDIR%\\Temp"],
        ),
        CleaningTask(
            id="prefetch",
            name="Prefetch (préchargement)",
            description="Supprime les fichiers .pf ; Windows les régénère automatiquement.",
            category="Performance",
            icon="⚡",
            requires_admin=True,
            paths=["%WINDIR%\\Prefetch"],
        ),
        CleaningTask(
            id="dns",
            name="Cache DNS (réseau)",
            description="Vide le cache de résolution de noms (ipconfig /flushdns).",
            category="Réseau",
            icon="🌐",
            requires_admin=True,
            commands=[["ipconfig", "/flushdns"]],
        ),
        CleaningTask(
            id="arp",
            name="Cache ARP (réseau)",
            description="Vide la table ARP. Nécessite les droits admin.",
            category="Réseau",
            icon="🔌",
            requires_admin=True,
            commands=[["netsh", "interface", "ip", "delete", "arpcache"]],
        ),
        CleaningTask(
            id="thumbnails",
            name="Miniatures Explorer",
            description="Supprime le cache des vignettes (thumbcache_*.db).",
            category="Quotidien",
            icon="🖼️",
            paths=[
                "%LOCALAPPDATA%\\Microsoft\\Windows\\Explorer\\thumbcache_*.db",
                "%LOCALAPPDATA%\\Microsoft\\Windows\\Explorer\\iconcache_*.db",
            ],
        ),
        CleaningTask(
            id="inet_cache",
            name="Cache Internet (INetCache)",
            description="Vide le cache Internet de Windows.",
            category="Quotidien",
            icon="📡",
            paths=["%LOCALAPPDATA%\\Microsoft\\Windows\\INetCache"],
        ),
        CleaningTask(
            id="error_reports",
            name="Rapports d'erreurs Windows (WER)",
            description="Supprime les rapports de plantage enregistrés.",
            category="Quotidien",
            icon="📄",
            paths=[
                "%LOCALAPPDATA%\\Microsoft\\Windows\\WER",
                "%PROGRAMDATA%\\Microsoft\\Windows\\WER",
            ],
        ),
        CleaningTask(
            id="recent_items",
            name="Éléments récents",
            description="Efface la liste des fichiers récents (affecte le menu Démarrer).",
            category="Confidentialité",
            icon="🕘",
            caution=True,
            enabled_by_default=False,
            paths=["%APPDATA%\\Microsoft\\Windows\\Recent"],
        ),
        CleaningTask(
            id="windows_update",
            name="Cache Windows Update",
            description="Vide les téléchargements en attente de Windows Update.",
            category="Performance",
            icon="🛠️",
            requires_admin=True,
            caution=True,
            enabled_by_default=False,
            paths=["%WINDIR%\\SoftwareDistribution\\Download"],
        ),
        CleaningTask(
            id="recycle_bin",
            name="Corbeille",
            description="Vide la corbeille de l'utilisateur courant.",
            category="Quotidien",
            icon="♻️",
            caution=True,
            enabled_by_default=False,
            recycle_bin=True,
        ),
        CleaningTask(
            id="edge_cache",
            name="Cache Microsoft Edge",
            description="Vide le cache des profils Edge (ignorer si le navigateur est ouvert).",
            category="Navigateurs",
            icon="🌍",
            caution=True,
            enabled_by_default=False,
            paths=[
                "%LOCALAPPDATA%\\Microsoft\\Edge\\User Data\\*\\Cache",
                "%LOCALAPPDATA%\\Microsoft\\Edge\\User Data\\*\\Code Cache",
                "%LOCALAPPDATA%\\Microsoft\\Edge\\User Data\\*\\GPUCache",
            ],
        ),
        CleaningTask(
            id="chrome_cache",
            name="Cache Google Chrome",
            description="Vide le cache des profils Chrome (ignorer si le navigateur est ouvert).",
            category="Navigateurs",
            icon="🔵",
            caution=True,
            enabled_by_default=False,
            paths=[
                "%LOCALAPPDATA%\\Google\\Chrome\\User Data\\*\\Cache",
                "%LOCALAPPDATA%\\Google\\Chrome\\User Data\\*\\Code Cache",
                "%LOCALAPPDATA%\\Google\\Chrome\\User Data\\*\\GPUCache",
            ],
        ),
        CleaningTask(
            id="firefox_cache",
            name="Cache Mozilla Firefox",
            description="Vide le cache des profils Firefox.",
            category="Navigateurs",
            icon="🦊",
            caution=True,
            enabled_by_default=False,
            paths=["%LOCALAPPDATA%\\Mozilla\\Firefox\\Profiles\\*\\cache2"],
        ),
        # ---- Windows / système (toujours caches uniquement) ----
        CleaningTask(
            id="delivery_optimization",
            name="Optimisation de livraison (P2P update)",
            description="Vide les fichiers partagés des mises à jour Windows.",
            category="Windows",
            icon="⬡", requires_admin=True, caution=True, enabled_by_default=False,
            paths=["%WINDIR%\\SoftwareDistribution\\DeliveryOptimization"],
        ),
        CleaningTask(
            id="windows_logs",
            name="Journaux d'installation Windows",
            description="Supprime les anciens journaux CBS / DISM.",
            category="Windows",
            icon="⬡", requires_admin=True, caution=True, enabled_by_default=False,
            paths=["%WINDIR%\\Logs\\CBS", "%WINDIR%\\Logs\\DISM"],
        ),
        CleaningTask(
            id="crash_dumps",
            name="Vidages mémoire (crash dumps)",
            description="Supprime les dumps de plantage enregistrés.",
            category="Windows",
            icon="⬡", caution=True, enabled_by_default=True,
            paths=[
                "%LOCALAPPDATA%\\CrashDumps",
                "%PROGRAMDATA%\\CrashDumps",
            ],
        ),
        CleaningTask(
            id="d3d_shaders",
            name="Cache des shaders DirectX",
            description="Supprime le cache de compilation des shaders (jeux).",
            category="Graphiques",
            icon="◆", caution=True, enabled_by_default=True,
            paths=[
                "%LOCALAPPDATA%\\D3DSCache",
                "%LOCALAPPDATA%\\Microsoft\\D3DSCache",
            ],
        ),
        CleaningTask(
            id="nvidia_shaders",
            name="Cache shaders NVIDIA",
            description="Vide DXCache / GLCache NVIDIA.",
            category="Graphiques",
            icon="◆", caution=True, enabled_by_default=False,
            paths=[
                "%LOCALAPPDATA%\\NVIDIA\\DXCache",
                "%LOCALAPPDATA%\\NVIDIA\\GLCache",
                "%LOCALAPPDATA%\\NVIDIA Corporation\\DXCache",
            ],
        ),
        CleaningTask(
            id="amd_shaders",
            name="Cache shaders AMD",
            description="Vide DxCache / GLCache AMD.",
            category="Graphiques",
            icon="◆", caution=True, enabled_by_default=False,
            paths=["%LOCALAPPDATA%\\AMD\\DxCache", "%LOCALAPPDATA%\\AMD\\GLCache"],
        ),
        # ---- Développeurs ----
        CleaningTask(
            id="npm_cache",
            name="Cache npm",
            description="Vide le cache du gestionnaire de paquets Node.js.",
            category="Développeur",
            icon="◇", enabled_by_default=False,
            paths=["%LOCALAPPDATA%\\npm-cache", "%APPDATA%\\npm\\Cache"],
        ),
        CleaningTask(
            id="pip_cache",
            name="Cache pip (Python)",
            description="Vide les paquets Python téléchargés.",
            category="Développeur",
            icon="◇", enabled_by_default=False,
            paths=["%LOCALAPPDATA%\\pip\\Cache"],
        ),
        CleaningTask(
            id="nuget_cache",
            name="Cache NuGet",
            description="Vide les paquets .NET téléchargés.",
            category="Développeur",
            icon="◇", caution=True, enabled_by_default=False,
            paths=["%USERPROFILE%\\.nuget\\packages"],
        ),
        CleaningTask(
            id="gradle_cache",
            name="Cache Gradle",
            description="Vide le cache de build Gradle (Android/Java).",
            category="Développeur",
            icon="◇", caution=True, enabled_by_default=False,
            paths=["%USERPROFILE%\\.gradle\\caches"],
        ),
        CleaningTask(
            id="maven_cache",
            name="Cache Maven",
            description="Vide le dépôt local Maven.",
            category="Développeur",
            icon="◇", caution=True, enabled_by_default=False,
            paths=["%USERPROFILE%\\.m2\\repository"],
        ),
        CleaningTask(
            id="yarn_cache",
            name="Cache Yarn",
            description="Vide le cache Yarn.",
            category="Développeur",
            icon="◇", enabled_by_default=False,
            paths=["%LOCALAPPDATA%\\Yarn\\Cache"],
        ),
        CleaningTask(
            id="pnpm_cache",
            name="Cache pnpm",
            description="Vide le store pnpm.",
            category="Développeur",
            icon="◇", enabled_by_default=False,
            paths=["%LOCALAPPDATA%\\pnpm-store"],
        ),
        CleaningTask(
            id="android_build_cache",
            name="Cache de build Android",
            description="Vide le build-cache du SDK Android.",
            category="Développeur",
            icon="◇", caution=True, enabled_by_default=False,
            paths=["%LOCALAPPDATA%\\Android\\Sdk\\build-cache"],
        ),
        # ---- Applications du quotidien ----
        CleaningTask(
            id="discord_cache",
            name="Cache Discord",
            description="Vide Cache et Code Cache de Discord.",
            category="Applications",
            icon="◈", caution=True, enabled_by_default=False,
            paths=[
                "%APPDATA%\\discord\\Cache",
                "%APPDATA%\\discord\\Code Cache",
                "%APPDATA%\\discord\\GPUCache",
            ],
        ),
        CleaningTask(
            id="spotify_cache",
            name="Cache Spotify",
            description="Vide le cache local de Spotify.",
            category="Applications",
            icon="◈", caution=True, enabled_by_default=False,
            paths=["%APPDATA%\\Spotify\\Cache"],
        ),
        CleaningTask(
            id="teams_cache",
            name="Cache Microsoft Teams",
            description="Vide le cache de Teams.",
            category="Applications",
            icon="◈", caution=True, enabled_by_default=False,
            paths=["%APPDATA%\\Microsoft\\Teams\\Cache"],
        ),
        CleaningTask(
            id="thunderbird_cache",
            name="Cache Thunderbird",
            description="Vide le cache des profils Thunderbird.",
            category="Applications",
            icon="◈", caution=True, enabled_by_default=False,
            paths=["%LOCALAPPDATA%\\Thunderbird\\Profiles\\*\\cache2"],
        ),
        CleaningTask(
            id="vscode_cache",
            name="Cache VS Code",
            description="Vide Cache et CachedData de Visual Studio Code.",
            category="Applications",
            icon="◈", caution=True, enabled_by_default=False,
            paths=["%APPDATA%\\Code\\Cache", "%APPDATA%\\Code\\CachedData"],
        ),
        CleaningTask(
            id="steam_shaders",
            name="Cache shaders Steam",
            description="Vide les shaders compilés des jeux Steam.",
            category="Graphiques",
            icon="◆", requires_admin=True, caution=True, enabled_by_default=False,
            paths=["%PROGRAMFILES(X86)%\\Steam\\steamapps\\shadercache"],
        ),
    ]


def _targets_for(task: CleaningTask) -> list[Path]:
    """Résout les chemins/patrons d'une tâche en chemins réels existants."""
    targets: list[Path] = []
    for raw in task.paths:
        expanded = utils.expand(raw)
        text = str(expanded)
        if "*" in text:
            try:
                from glob import glob

                targets.extend(Path(match) for match in glob(text))
            except Exception:
                continue
        elif expanded.exists():
            targets.append(expanded)
    return targets


def estimate_size(task: CleaningTask) -> int:
    """Estime la taille libérable par une tâche (lecture seule)."""
    total = 0
    for target in _targets_for(task):
        if not utils.is_path_safe(target):
            continue
        try:
            if target.is_file():
                total += target.stat().st_size
            elif target.is_dir():
                for root, directories, files in __import__("os").walk(target):
                    # Même garde-fou que pour la suppression : aucun chemin
                    # interdit ni lien/jonction ne doit être compté.
                    directories[:] = [
                        name for name in directories
                        if not (Path(root) / name).is_symlink()
                        and utils.is_path_safe(Path(root) / name)
                    ]
                    for name in files:
                        child = Path(root) / name
                        if child.is_symlink() or not utils.is_path_safe(child):
                            continue
                        try:
                            total += child.stat().st_size
                        except OSError:
                            continue
        except OSError:
            continue
    return total


def _delete_path(
    path: Path,
    result: CleaningResult,
    preserve: bool = False,
    stop_event=None,
) -> None:
    """Supprime un fichier ou vide un dossier avec les garde-fou de sécurité.

    preserve=True garde le dossier racine de la tâche (les sous-dossiers vides
    sont, eux, supprimés). ``stop_event`` permet un arrêt d'urgence entre deux
    éléments : jamais au milieu d'une suppression déjà commencée.
    """
    if stop_event is not None and stop_event.is_set():
        result.cancelled = True
        return
    if not utils.is_path_safe(path):
        result.errors.append(f"Refus sécurisé : {path}")
        log(f"Suppression refusée (chemin interdit) : {path}", "SECURITY")
        return
    try:
        if path.is_symlink() or path.is_file():
            size = path.stat().st_size
            path.unlink()
            result.freed_bytes += size
            result.deleted_count += 1
        elif path.is_dir():
            # On vide le CONTENU du dossier mais on garde le dossier lui-même :
            # Windows et les applications s'attendent à le trouver.
            try:
                children = list(path.iterdir())
            except (PermissionError, OSError) as exc:
                result.skipped_count += 1
                log(f"Ignoré (verrouillé ou inaccessible) : {path} — {exc}", "DEBUG")
                return
            for child in children:
                if stop_event is not None and stop_event.is_set():
                    result.cancelled = True
                    return
                _delete_path(child, result, stop_event=stop_event)
                if result.cancelled:
                    return
            if stop_event is not None and stop_event.is_set():
                result.cancelled = True
                return
            if not preserve:
                try:
                    path.rmdir()  # supprime le sous-dossier s'il est vide
                except OSError:
                    pass
    except (PermissionError, OSError) as exc:
        # Fichier verrouillé / en cours d'utilisation : on ignore proprement.
        result.skipped_count += 1
        log(f"Ignoré (verrouillé ou inaccessible) : {path} — {exc}", "DEBUG")


def empty_recycle_bin() -> bool:
    """Vide la corbeille sans invite ni son."""
    try:
        # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND = 0x7
        result = __import__("ctypes").windll.shell32.SHEmptyRecycleBinW(None, None, 0x7)
        return result == 0
    except Exception as exc:
        log(f"Corbeille : {exc}", "WARNING")
        return False


def clean_task(
    task: CleaningTask, *, record_history: bool = True, stop_event=None
) -> CleaningResult:
    """Exécute une tâche de nettoyage et retourne son résultat.

    ``record_history=False`` est utilisé par ``clean_tasks`` pour n'enregistrer
    qu'une seule entrée par opération complète (pas de double comptage).
    ``stop_event`` autorise un arrêt d'urgence entre deux éléments.
    """
    result = CleaningResult(task_id=task.id, task_name=task.name)
    log(f"Début nettoyage : {task.name}")

    for target in _targets_for(task):
        if stop_event is not None and stop_event.is_set():
            result.cancelled = True
            break
        _delete_path(target, result, preserve=True, stop_event=stop_event)
        if result.cancelled:
            break

    for command in task.commands:
        if stop_event is not None and stop_event.is_set():
            result.cancelled = True
            break
        ok, output = utils.run_command(command)
        if ok:
            result.commands_ok += 1
        else:
            result.errors.append(f"Commande {' '.join(command)} : {output or 'échec'}")
        log(f"Commande {' '.join(command)} -> {'OK' if ok else 'échec'}", "INFO" if ok else "WARNING")

    if task.recycle_bin and not result.cancelled:
        if empty_recycle_bin():
            result.commands_ok += 1
            result.details = "Corbeille vidée."
        else:
            result.errors.append("Impossible de vider la corbeille.")

    result.details = result.details or (
        f"{result.deleted_count} élément(s) supprimé(s), "
        f"{result.skipped_count} ignoré(s) (verrouillés)."
    )
    if result.cancelled and result.deleted_count:
        result.irreversible_note = (
            f"Arrêt d'urgence : {result.deleted_count} élément(s) déjà supprimé(s) "
            "de façon irréversible ; aucune suppression supplémentaire effectuée."
        )
        log(f"Arrêt d'urgence : {task.name} — {result.irreversible_note}", "WARNING")
    log(
        f"Fin nettoyage : {task.name} — "
        f"{utils.format_size(result.freed_bytes)} libérés, "
        f"{result.deleted_count} supprimés, {result.skipped_count} ignorés"
        + (" — ARRÊT D'URGENCE" if result.cancelled else "")
    )
    if record_history:
        clean_history.record([result], source=f"tache:{task.id}")
    return result


def clean_tasks(
    tasks: list[CleaningTask],
    progress_callback=None,
    stop_event=None,
) -> list[CleaningResult]:
    """Exécute plusieurs tâches séquentiellement, avec arrêt d'urgence coopératif."""
    results: list[CleaningResult] = []
    total = len(tasks)
    for index, task in enumerate(tasks, start=1):
        if stop_event is not None and stop_event.is_set():
            log(f"Arrêt d'urgence : tâche {task.name} non démarrée.")
            break
        if progress_callback:
            progress_callback(index, total, f"Nettoyage : {task.name}", 0)
        result = clean_task(task, record_history=False, stop_event=stop_event)
        results.append(result)
        if progress_callback:
            progress_callback(index, total, f"Terminé : {task.name}", index / total)
        if result.cancelled:
            log(f"Arrêt d'urgence : nettoyage interrompu pendant {task.name}.", "WARNING")
            break
    if results:
        source = "arrêt d'urgence (partiel)" if any(item.cancelled for item in results) else "nettoyage"
        clean_history.record(results, source=source)
        if source != "nettoyage":
            deleted = sum(item.deleted_count for item in results)
            log(
                f"Arrêt d'urgence : opération partielle enregistrée — {deleted} élément(s) "
                "déjà supprimé(s), non restaurables par l'application.",
                "WARNING",
            )
    return results
