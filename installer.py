"""Installateur autonome de The Golden Clean.

Compilé en un seul EXE : il contient l'application (déjà compilée en mode
onedir pour un démarrage rapide), l'installe dans %LOCALAPPDATA%, crée les
raccourcis et l'entrée de désinstallation Windows.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import ctypes
import customtkinter as ctk
import winreg

APP_NAME = "The Golden Clean"
VERSION = "5.8.0"
PUBLISHER = "The Golden Clean"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\TheGoldenClean"

BG = "#0B0E14"
PANEL = "#121722"
BORDER = "#243049"
ACCENT = "#00E5FF"
GREEN = "#00FFA3"
ORANGE = "#FFB020"
RED = "#F45B5B"
TEXT = "#E8F1FF"
MUTED = "#8494AC"


def install_dir() -> Path:
    return Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / APP_NAME


def start_menu_dir() -> Path:
    return (
        Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
        / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME
    )


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def desktop_dir() -> Path:
    return Path(os.environ.get("USERPROFILE", Path.home())) / "Desktop"


def payload_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "_app_payload"  # type: ignore[attr-defined]
    return Path(__file__).parent / "dist" / "The Golden Clean"


def app_executable() -> Path:
    return install_dir() / "The Golden Clean.exe"


def _run_powershell(script: str) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=25,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.returncode == 0, (result.stderr or "").strip()
    except Exception as exc:
        return False, str(exc)


def _shortcut(path: Path, target: Path, working: Path) -> bool:
    if not target.exists():
        return False
    # Échappement des apostrophes : un profil Windows peut contenir un "'".
    shortcut_path = str(path).replace("'", "''")
    target_path = str(target).replace("'", "''")
    working_path = str(working).replace("'", "''")
    script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut('{shortcut_path}'); "
        f"$sc.TargetPath = '{target_path}'; "
        f"$sc.WorkingDirectory = '{working_path}'; "
        f"$sc.IconLocation = '{target_path},0'; "
        "$sc.Save()"
    )
    ok, error = _run_powershell(script)
    if not ok:
        print(f"Raccourci non créé ({path.name}) : {error}", file=sys.stderr)
    return ok


def register_uninstall(installer_path: Path) -> bool:
    """Enregistre la désinstallation ; retourne False si le registre a refusé."""
    try:
        root = winreg.HKEY_LOCAL_MACHINE if is_admin() else winreg.HKEY_CURRENT_USER
        with winreg.CreateKey(root, UNINSTALL_KEY) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
            winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir()))
            winreg.SetValueEx(
                key, "UninstallString", 0, winreg.REG_SZ,
                f'"{installer_path}" --uninstall',
            )
            winreg.SetValueEx(
                key, "DisplayIcon", 0, winreg.REG_SZ, str(app_executable())
            )
        return True
    except Exception as exc:
        print(f"Entrée de désinstallation non enregistrée : {exc}", file=sys.stderr)
        return False


def do_install() -> tuple[bool, str, int]:
    payload = payload_dir()
    if not payload.exists():
        return False, "Payload introuvable (installateur incomplet).", 0
    if not is_admin():
        return False, "Droits administrateur requis (Program Files).", 0

    target = install_dir()
    target.mkdir(parents=True, exist_ok=True)
    copied = 0
    for item in payload.iterdir():
        destination = target / item.name
        try:
            if item.is_dir():
                shutil.copytree(item, destination, dirs_exist_ok=True)
                copied += sum(1 for _ in destination.rglob("*") if _.is_file())
            else:
                shutil.copy2(item, destination)
                copied += 1
        except Exception as exc:
            return False, f"Copie interrompue : {exc}", copied

    exe = app_executable()
    if not exe.exists():
        return False, "Exécutable principal absent après copie.", copied

    menu = start_menu_dir()
    menu.mkdir(parents=True, exist_ok=True)
    shortcuts = 1 if _shortcut(menu / f"{APP_NAME}.lnk", exe, target) else 0
    desktop = desktop_dir()
    if desktop.exists() and _shortcut(desktop / f"{APP_NAME}.lnk", exe, target):
        shortcuts += 1

    # On embarque le désinstalleur dans le dossier d'installation :
    # la désinstallation reste disponible même si l'utilisateur supprime le Setup.
    installer_path = Path(sys.argv[0]).resolve()
    if getattr(sys, "frozen", False):
        bundled_uninstaller = target / "Uninstall.exe"
        try:
            shutil.copy2(installer_path, bundled_uninstaller)
            installer_path = bundled_uninstaller
        except Exception:
            pass
    registered = register_uninstall(installer_path)
    summary = f"{target} · {shortcuts} raccourci(s)" + (
        "" if registered else " · entrée Windows non enregistrée"
    )
    return True, summary, copied


def do_uninstall() -> tuple[bool, str]:
    messages: list[str] = []
    target = install_dir()
    running = Path(sys.argv[0]).resolve()
    try:
        shutil.rmtree(target)
        messages.append("Application supprimée.")
    except Exception:
        # Windows verrouille l'exe en cours d'exécution : on supprime le reste.
        try:
            for item in sorted(target.rglob("*"), key=lambda path: len(path.parts), reverse=True):
                if item.resolve() == running:
                    continue
                try:
                    item.unlink() if item.is_file() else item.rmdir()
                except Exception:
                    pass
            messages.append("Application supprimée (exe en cours ignoré).")
        except Exception:
            messages.append("Dossier applicatif déjà absent.")
    for link in (start_menu_dir() / f"{APP_NAME}.lnk", desktop_dir() / f"{APP_NAME}.lnk"):
        try:
            if link.exists():
                link.unlink()
                messages.append(f"Raccourci supprimé : {link.name}")
        except Exception:
            pass
    try:
        shutil.rmtree(start_menu_dir())
    except Exception:
        pass
    registry_removed = False
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            winreg.DeleteKey(root, UNINSTALL_KEY)
            registry_removed = True
            messages.append("Entrée Windows retirée.")
        except OSError:
            continue
    if not registry_removed:
        messages.append("Aucune entrée Windows à retirer (ou accès refusé).")
    ok = not target.exists()
    if not ok:
        messages.append("Redémarre Windows pour supprimer l'exécutable encore ouvert.")
    return ok, "\n".join(messages)


def launch_app() -> None:
    exe = app_executable()
    if exe.exists():
        subprocess.Popen([str(exe)], cwd=str(exe.parent))


def stop_running_app() -> bool:
    """Ferme l'application avant de remplacer son exécutable (mode --update)."""
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "The Golden Clean.exe"],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return True
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"Fermeture de l'application impossible : {exc}", file=sys.stderr)
        return False


def run_headless() -> None:
    if "--uninstall" in sys.argv:
        _ok, message = do_uninstall()
        try:
            from tkinter import messagebox
            import tkinter as tk

            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo("Désinstallation", message)
            root.destroy()
        except Exception:
            pass
        return
    if "--update" in sys.argv:
        stop_running_app()
        ok, message, _count = do_install()
        if ok:
            launch_app()
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo(
                "Mise à jour",
                ("Terminée.\n\n" + message) if ok else ("Échec.\n\n" + message),
            )
            root.destroy()
        except Exception:
            pass
        return
    ok, message, _count = do_install()
    if ok:
        launch_app()
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(
            "Installation",
            ("Terminée.\n\n" + message) if ok else ("Échec.\n\n" + message),
        )
        root.destroy()
    except Exception:
        pass


class InstallerUI(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(f"Installation — {APP_NAME}")
        self.geometry("520x440")
        self.resizable(False, False)
        self.configure(fg_color=BG)

        panel = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=18, border_width=1, border_color=BORDER)
        panel.pack(fill="both", expand=True, padx=24, pady=24)

        ctk.CTkLabel(panel, text="TGC", font=("Cascadia Mono", 34, "bold"), text_color=ACCENT).pack(pady=(26, 4))
        ctk.CTkLabel(panel, text=APP_NAME, font=("Segoe UI", 22, "bold"), text_color=TEXT).pack()
        ctk.CTkLabel(
            panel, text="The Golden Clean  •  INSTALLATEUR OFFICIEL",
            font=("Cascadia Mono", 10), text_color=ACCENT,
        ).pack(pady=(2, 16))

        ctk.CTkFrame(panel, height=1, fg_color=BORDER).pack(fill="x", padx=28)
        ctk.CTkLabel(
            panel,
            text=(
                "Installation officielle dans Program Files (droits admin requis).\n"
                "Raccourcis Bureau et menu Démarrer créés automatiquement.\n"
                "Désinstallation disponible dans les paramètres Windows."
            ),
            font=("Segoe UI", 11), text_color=MUTED, justify="left", anchor="w",
        ).pack(fill="x", padx=30, pady=16)

        self.path_label = ctk.CTkLabel(
            panel, text=f"Destination : {install_dir()}",
            font=("Cascadia Mono", 10), text_color=MUTED, anchor="w",
        )
        self.path_label.pack(fill="x", padx=30)

        self.status = ctk.CTkLabel(
            panel, text="", font=("Segoe UI", 11), text_color=GREEN, anchor="w"
        )
        self.status.pack(fill="x", padx=30, pady=(10, 0))

        if not is_admin():
            self.status.configure(text="⚠ Relance en administrateur (UAC) pour installer dans Program Files.")
            self.status.configure(text_color=ORANGE)

        buttons = ctk.CTkFrame(panel, fg_color="transparent")
        buttons.pack(fill="x", padx=28, pady=(14, 24))
        ctk.CTkButton(
            buttons, text="INSTALLER", height=40, font=("Segoe UI", 13, "bold"),
            fg_color=ACCENT, hover_color="#00B8D4", text_color=BG,
            command=self._install,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            buttons, text="LANCER", height=40, font=("Segoe UI", 12),
            fg_color=PANEL, border_width=1, border_color=BORDER,
            text_color=TEXT, command=launch_app,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            buttons, text="DÉSINSTALLER", height=40, font=("Segoe UI", 12),
            fg_color=shade(RED, 0.18), text_color=RED,
            command=self._uninstall,
        ).pack(side="left")

    def _install(self) -> None:
        self.status.configure(text="Installation en cours…")
        self.update_idletasks()
        ok, message, count = do_install()
        self.status.configure(
            text=("OK — " if ok else "ÉCHEC — ") + message + f"  ({count} fichiers)"
        )
        if ok:
            launch_app()

    def _uninstall(self) -> None:
        _ok, message = do_uninstall()
        self.status.configure(text=message.replace("\n", "  •  "))


def shade(hex_color: str, factor: float) -> str:
    value = hex_color.lstrip("#")
    channels = [int(value[i : i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(
        f"{max(0, min(255, int(channel * factor))):02x}" for channel in channels
    )


def main() -> None:
    if (
        "--uninstall" in sys.argv
        or "--silent" in sys.argv
        or "--install" in sys.argv
        or "--update" in sys.argv
    ):
        run_headless()
        return
    InstallerUI().mainloop()


if __name__ == "__main__":
    main()
