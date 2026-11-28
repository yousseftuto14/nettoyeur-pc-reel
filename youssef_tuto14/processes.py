"""Analyse des processus en cours et libération mémoire/CPU contrôlée.

Aucun processus critique ou lié à la sécurité n'est terminable depuis l'interface.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

import psutil

from . import protection, utils
from .config import PROTECTED_PROCESS_NAMES
from .startup import is_protected
from .utils import log

_CACHE: dict[int, float] = {}


@dataclass
class ProcessInfo:
    pid: int
    name: str
    cpu: float
    memory_mb: float
    threads: int
    status: str
    exe: str
    protected: bool

    def as_row(self) -> tuple:
        return (
            self.name,
            self.pid,
            f"{self.cpu:.1f} %",
            f"{self.memory_mb:.1f} Mo",
            self.threads,
            "🔒" if self.protected else "",
        )


def is_protected_runtime(name: str, whitelist: set[str] | None = None) -> bool:
    """Version rapide (sans appel disque si whitelist fournie)."""
    return _is_protected_process(name, "", whitelist)


def prime_cpu() -> None:
    """Initialise le calcul du % CPU (premier appel psutil = 0)."""
    for process in psutil.process_iter(["pid"]):
        try:
            process.cpu_percent(interval=None)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue


def _is_protected_process(name: str, exe: str, whitelist: set[str] | None = None) -> bool:
    lowered = name.lower()
    if lowered in PROTECTED_PROCESS_NAMES:
        return True
    if is_protected(name, exe):
        return True
    if whitelist is None:
        whitelist = protection.load_whitelist()
    if lowered in whitelist:
        return True
    return False


def list_processes(sort_by: str = "memory", limit: int | None = None) -> list[ProcessInfo]:
    """Retourne les processus avec leur usage CPU/RAM."""
    whitelist = protection.load_whitelist()
    results: list[ProcessInfo] = []
    for process in psutil.process_iter(["pid", "name"]):
        try:
            pid = process.pid
            name = process.info.get("name") or "?"
            cpu = process.cpu_percent(interval=None)
            memory = process.memory_info().rss / (1024 * 1024)
            try:
                threads = process.num_threads()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                threads = 0
            try:
                status = process.status()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                status = "?"
            try:
                exe = process.exe() or ""
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                exe = ""
            results.append(
                ProcessInfo(
                    pid=pid,
                    name=name,
                    cpu=float(cpu),
                    memory_mb=float(memory),
                    threads=threads,
                    status=str(status),
                    exe=exe,
                    protected=_is_protected_process(name, exe, whitelist),
                )
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    reverse = True
    if sort_by == "cpu":
        results.sort(key=lambda item: item.cpu, reverse=reverse)
    elif sort_by == "name":
        results.sort(key=lambda item: item.name.lower())
        reverse = False
    else:
        results.sort(key=lambda item: item.memory_mb, reverse=True)

    return results[:limit] if limit else results


def get_details(pid: int) -> dict[str, str]:
    """Détails d'un processus."""
    try:
        process = psutil.Process(pid)
        with process.oneshot():
            created = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(process.create_time()))
            return {
                "PID": str(pid),
                "Nom": process.name(),
                "Chemin": process.exe() or "—",
                "Ligne de commande": " ".join(process.cmdline())[:400] or "—",
                "État": process.status(),
                "Threads": str(process.num_threads()),
                "Mémoire": f"{process.memory_info().rss / (1024 * 1024):.1f} Mo",
                "CPU": f"{process.cpu_percent(interval=None):.1f} %",
                "Démarré le": created,
                "Protégé": "Oui" if _is_protected_process(process.name(), process.exe() or "") else "Non",
            }
    except Exception as exc:
        return {"Erreur": str(exc)}


def terminate_process(pid: int) -> tuple[bool, str]:
    """Termine un processus non protégé (terminaison douce puis forcée)."""
    if pid == os.getpid():
        return False, "Impossible de fermer The Golden Clean lui-même."
    try:
        process = psutil.Process(pid)
        name = process.name()
        exe = process.exe() or ""
    except Exception as exc:
        return False, f"Processus introuvable : {exc}"

    if _is_protected_process(name, exe):
        log(f"Refus de fermeture (protégé) : {name} ({pid})", "SECURITY")
        return False, f"« {name} » est protégé — fermeture refusée."

    try:
        process.terminate()
        try:
            process.wait(timeout=3)
        except psutil.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)
        log(f"Processus fermé : {name} ({pid})")
        return True, f"« {name} » fermé."
    except Exception as exc:
        log(f"Échec fermeture {name} : {exc}", "WARNING")
        return False, f"Échec : {exc}"


def get_summary() -> dict[str, str]:
    """Indicateurs système pour le tableau de bord."""
    try:
        cpu = psutil.cpu_percent(interval=None)
    except Exception:
        cpu = 0.0
    memory = psutil.virtual_memory()
    try:
        disk = psutil.disk_usage("C:\\")
        disk_text = f"{disk.percent:.0f} % ({utils.format_size(disk.free)} libres)"
    except Exception:
        disk_text = "—"
    return {
        "cpu": f"{cpu:.0f} %",
        "cpu_value": cpu,
        "ram": f"{memory.percent:.0f} %",
        "ram_value": memory.percent,
        "ram_detail": f"{utils.format_size(memory.used)} / {utils.format_size(memory.total)}",
        "disk": disk_text,
        "processes": str(len(psutil.pids())),
        "uptime": utils.uptime(),
        "admin": "Oui" if utils.is_admin() else "Non",
    }


def resource_hogs(cpu_threshold: float = 3.0, memory_threshold: float = 150.0) -> list[ProcessInfo]:
    """Processes qui consomment beaucoup et qui ne sont pas protégés."""
    return [
        process
        for process in list_processes()
        if not process.protected
        and (process.cpu >= cpu_threshold or process.memory_mb >= memory_threshold)
    ]


def collect_safe_processes(min_memory_mb: float = 0.0) -> list[tuple[int, str, float]]:
    """Processus fermables sans risque : ni système, ni sécurité, ni protégés par Youssef.

    Critères supplémentaires : l'exécutable ne doit pas se trouver dans C:\\Windows,
    et l'application elle-même est toujours exclue.
    """
    whitelist = protection.load_whitelist()
    windows_root = str(__import__("os").environ.get("WINDIR", r"C:\Windows")).lower()
    current_pid = os.getpid()
    safe: list[tuple[int, str, float]] = []

    for process in psutil.process_iter(["pid", "name"]):
        try:
            pid = process.pid
            name = process.info.get("name") or ""
            if not name or pid == current_pid:
                continue
            if _is_protected_process(name, "", whitelist):
                continue
            try:
                exe = (process.exe() or "").lower()
            except (psutil.AccessDenied, psutil.NoSuchProcess):
                exe = ""
            if exe.startswith(windows_root):
                continue
            memory = process.memory_info().rss / (1024 * 1024)
            if memory >= min_memory_mb:
                safe.append((pid, name, memory))
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    return sorted(safe, key=lambda item: item[2], reverse=True)


def terminate_many(items: list[tuple[int, str, float]]) -> list[tuple[bool, str]]:
    """Ferme plusieurs processus et retourne un résultat par élément."""
    results: list[tuple[bool, str]] = []
    for pid, name, _memory in items:
        ok, message = terminate_process(pid)
        results.append((ok, message or name))
    return results
