"""Gestion des programmes au démarrage — désactivation réversible.

Aucune entrée n'est supprimée définitivement :
  * registre  -> la valeur est déplacée dans une clé de sauvegarde dédiée ;
  * dossier   -> le raccourci est déplacé dans un dossier de sauvegarde ;
  * restauration possible à tout moment depuis l'onglet Démarrage.

Les entrées liées à la sécurité (Defender, antivirus, firewall…) sont
protégées et ne peuvent pas être désactivées.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import winreg

from . import config, utils
from .utils import log

BACKUP_KEY = r"Software\Microsoft\TheGoldenClean\DisabledStartup"


@dataclass
class StartupEntry:
    name: str
    command: str
    location: str
    enabled: bool = True
    protected: bool = False
    kind: str = "registry"  # "registry" | "folder"
    root_name: str = ""
    key_path: str = ""
    value_name: str = ""
    item_path: str = ""
    view: int = 0  # 0 = natif, 1 = 32 bits (HKLM)
    state_key: str = ""

    def as_row(self) -> tuple:
        status = "🟢 Actif" if self.enabled else "🔴 Désactivé"
        if self.protected:
            status += " 🔒"
        return (self.name, self.location, status, self.command)


# ---------------------------------------------------------------------------
# Utilitaires état / protection
# ---------------------------------------------------------------------------
def _sanitize(value: str) -> str:
    return "".join(char if char.isalnum() or char in "-_" else "_" for char in value)


def _load_state() -> dict:
    try:
        if config.STATE_FILE.exists():
            data = json.loads(config.STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("registry", {})
                data.setdefault("folder", {})
                return data
    except Exception as exc:
        log(f"Lecture état démarrage : {exc}", "WARNING")
    return {"registry": {}, "folder": {}}


def _save_state(state: dict) -> None:
    """Écriture atomique : jamais un état de démarrage à moitié écrit."""
    try:
        config.ensure_app_dirs()
        temporary = Path(str(config.STATE_FILE) + ".tmp")
        temporary.write_text(
            json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        temporary.replace(config.STATE_FILE)
    except Exception as exc:
        log(f"Écriture état démarrage : {exc}", "WARNING")


def is_protected(name: str, command: str) -> bool:
    haystack = f"{name} {command}".lower()
    return any(keyword in haystack for keyword in config.PROTECTED_STARTUP_KEYWORDS)


def _registry_key(root, key_path: str, writable: bool = False, view: int = 0):
    access = winreg.KEY_ALL_ACCESS if writable else winreg.KEY_READ
    if view == 1:
        access |= getattr(winreg, "KEY_WOW64_32KEY", 0)
    return winreg.OpenKey(root, key_path, 0, access)


def _create_registry_key(root, key_path: str, view: int = 0):
    """Crée (ou ouvre) une clé avec les bons droits et la bonne vue WOW64."""
    access = winreg.KEY_ALL_ACCESS
    if view == 1:
        access |= getattr(winreg, "KEY_WOW64_32KEY", 0)
    return winreg.CreateKeyEx(root, key_path, 0, access)


# ---------------------------------------------------------------------------
# Lecture des entrées
# ---------------------------------------------------------------------------
def list_entries() -> list[StartupEntry]:
    """Liste les entrées de démarrage actives (registre + dossiers)."""
    entries: list[StartupEntry] = []

    run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    roots = [
        (winreg.HKEY_CURRENT_USER, "HKCU", 0),
        (winreg.HKEY_LOCAL_MACHINE, "HKLM", 0),
    ]
    if getattr(winreg, "KEY_WOW64_32KEY", None) is not None:
        roots.append((winreg.HKEY_LOCAL_MACHINE, "HKLM (32 bits)", 1))

    for root, root_name, view in roots:
        try:
            with _registry_key(root, run_key, view=view) as key:
                index = 0
                while True:
                    try:
                        name, command, _kind = winreg.EnumValue(key, index)
                    except OSError:
                        break
                    index += 1
                    if not name or not command:
                        continue
                    state_key = f"registry|{root_name}|{name}|{view}"
                    entries.append(
                        StartupEntry(
                            name=name,
                            command=str(command),
                            location=f"Registre ({root_name})",
                            protected=is_protected(name, str(command)),
                            kind="registry",
                            root_name=root_name,
                            key_path=run_key,
                            value_name=name,
                            view=view,
                            state_key=state_key,
                        )
                    )
        except OSError as exc:
            log(f"Lecture Run {root_name} : {exc}", "DEBUG")

    startup_dirs = [
        (utils.expand("%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup"), "Démarrage (utilisateur)"),
        (utils.expand("%PROGRAMDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup"), "Démarrage (tous)"),
    ]
    for folder, label in startup_dirs:
        if not folder.exists():
            continue
        for item in folder.iterdir():
            if item.name.startswith("~$"):
                continue
            try:
                command = str(item)
                entries.append(
                    StartupEntry(
                        name=item.stem,
                        command=command,
                        location=label,
                        protected=is_protected(item.stem, command),
                        kind="folder",
                        item_path=str(item),
                        state_key=f"folder|{label}|{item.name}",
                    )
                )
            except OSError as exc:
                log(f"Lecture démarrage {item} : {exc}", "DEBUG")

    return sorted(entries, key=lambda entry: (entry.protected, entry.name.lower()))


def list_disabled() -> list[StartupEntry]:
    """Liste les entrées désactivées (à partir du fichier d'état)."""
    state = _load_state()
    entries: list[StartupEntry] = []

    for key, info in state["registry"].items():
        root = winreg.HKEY_CURRENT_USER if info.get("root") == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        entries.append(
            StartupEntry(
                name=info.get("name", key),
                command=info.get("command", ""),
                location=f"Registre ({info.get('root', 'HKCU')})",
                enabled=False,
                protected=False,
                kind="registry",
                root_name=info.get("root", "HKCU"),
                key_path=info.get("key_path", ""),
                value_name=info.get("value_name", ""),
                view=int(info.get("view", 0)),
                state_key=key,
            )
        )

    for key, info in state["folder"].items():
        entries.append(
            StartupEntry(
                name=info.get("name", key),
                command=info.get("original_path", ""),
                location=info.get("location", "Démarrage"),
                enabled=False,
                protected=False,
                kind="folder",
                item_path=info.get("backup_path", ""),
                state_key=key,
            )
        )
    return sorted(entries, key=lambda entry: entry.name.lower())


# ---------------------------------------------------------------------------
# Désactivation / restauration
# ---------------------------------------------------------------------------
def disable(entry: StartupEntry) -> tuple[bool, str]:
    """Désactive une entrée de façon réversible."""
    if entry.protected:
        return False, "Entrée protégée (sécurité Windows) — désactivation refusée."

    state = _load_state()
    if entry.state_key in state["registry"] or entry.state_key in state["folder"]:
        return False, "Cette entrée est déjà désactivée."

    try:
        if entry.kind == "registry":
            root = winreg.HKEY_CURRENT_USER if entry.root_name == "HKCU" else winreg.HKEY_LOCAL_MACHINE
            with _create_registry_key(root, BACKUP_KEY, view=entry.view) as backup:
                winreg.SetValueEx(
                    backup, _sanitize(entry.state_key), 0, winreg.REG_SZ, entry.command
                )
            with _registry_key(root, entry.key_path, writable=True, view=entry.view) as key:
                winreg.DeleteValue(key, entry.value_name)
            state["registry"][entry.state_key] = {
                "name": entry.name,
                "command": entry.command,
                "root": entry.root_name,
                "key_path": entry.key_path,
                "value_name": entry.value_name,
                "view": entry.view,
            }
        else:
            source = Path(entry.item_path)
            if not source.exists():
                return False, "Le raccourci n'existe plus."
            config.ensure_app_dirs()
            destination = config.STARTUP_BACKUP_DIR / f"{utils.timestamp()}_{_sanitize(entry.name)}.lnk"
            shutil.move(str(source), str(destination))
            state["folder"][entry.state_key] = {
                "name": entry.name,
                "original_path": entry.item_path,
                "backup_path": str(destination),
                "location": entry.location,
            }
        _save_state(state)
        log(f"Démarrage désactivé : {entry.name} ({entry.location})")
        return True, f"« {entry.name} » désactivé (restaurable)."
    except Exception as exc:
        log(f"Échec désactivation {entry.name} : {exc}", "WARNING")
        return False, f"Échec : {exc}"


def restore(entry: StartupEntry) -> tuple[bool, str]:
    """Restaure une entrée précédemment désactivée."""
    state = _load_state()
    try:
        if entry.kind == "registry":
            info = state["registry"].pop(entry.state_key, None)
            if not info:
                return False, "Sauvegarde introuvable."
            root = winreg.HKEY_CURRENT_USER if info["root"] == "HKCU" else winreg.HKEY_LOCAL_MACHINE
            view = int(info.get("view", 0))
            with _registry_key(root, info["key_path"], writable=True, view=view) as key:
                winreg.SetValueEx(key, info["value_name"], 0, winreg.REG_SZ, info["command"])
            with _registry_key(root, BACKUP_KEY, writable=True, view=view) as backup:
                try:
                    winreg.DeleteValue(backup, _sanitize(entry.state_key))
                except OSError:
                    pass
        else:
            info = state["folder"].pop(entry.state_key, None)
            if not info:
                return False, "Sauvegarde introuvable."
            backup_path = Path(info["backup_path"])
            destination = Path(info["original_path"])
            destination.parent.mkdir(parents=True, exist_ok=True)
            if backup_path.exists():
                shutil.move(str(backup_path), str(destination))
        _save_state(state)
        log(f"Démarrage restauré : {entry.name}")
        return True, f"« {entry.name} » restauré."
    except Exception as exc:
        log(f"Échec restauration {entry.name} : {exc}", "WARNING")
        return False, f"Échec : {exc}"


def disabled_count() -> int:
    state = _load_state()
    return len(state["registry"]) + len(state["folder"])
