"""Smoke tests 5.8.0 — non-régression 5.6.0 (signature GPG, fond photo, updater).

Aucun réseau réel : ``urlopen`` est remplacé par une réponse en mémoire.
Aucune télémétrie : APPDATA est redirigé vers un dossier temporaire.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="tgc-smoke-56-"))
os.environ["APPDATA"] = str(TMP)
sys.path.insert(0, str(ROOT))

from youssef_tuto14 import (  # noqa: E402
    __version__, config, i18n, release_signing, settings, theme, updater, version,
)
import installer  # noqa: E402

CHECKS = 0
FAILURES: list[str] = []


def check(label: str, condition, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if condition:
        print(f"  OK   {label}")
    else:
        message = label + (f" — {detail}" if detail else "")
        FAILURES.append(message)
        print(f"  FAIL {message}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


class FakeResponse:
    """Réponse HTTPS factice, sans aucun accès réseau."""

    def __init__(self, payload: bytes, status: int = 200) -> None:
        self.payload = payload
        self.status = status
        self.headers = {"Content-Length": str(len(payload))}

    def read(self, size=-1):
        if size is None or size < 0:
            data, self.payload = self.payload, b""
            return data
        data, self.payload = self.payload[:size], self.payload[size:]
        return data

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


REAL_URLopen = urllib.request.urlopen

# ---------------------------------------------------------------------------
section("1. Version 5.8.0 et identifiants inchangés")
check("config.VERSION", config.VERSION == "5.8.0", config.VERSION)
check("version.VERSION", version.VERSION == "5.8.0", version.VERSION)
check("__version__", __version__ == "5.8.0", __version__)
check("installer.VERSION", installer.VERSION == "5.8.0", installer.VERSION)
check("espace de noms conservé", (ROOT / "youssef_tuto14" / "__init__.py").is_file())
check("dépôt conservé", config.GITHUB_REPO == "yousseftuto14/the-golden-clean")
check("clé registre conservée", "TheGoldenClean" in (ROOT / "youssef_tuto14" / "startup.py").read_text(encoding="utf-8"))

# ---------------------------------------------------------------------------
section("2. Signature GPG (valeurs publiques uniquement)")
check("empreinte configurée", config.GPG_FINGERPRINT == "DE5E0B8823480D26ED4573B877432C7527C78345")
check("empreinte exposée", release_signing.fingerprint() == config.GPG_FINGERPRINT)
check("URL clé publique HTTPS", config.GPG_PUBLIC_KEY_URL.startswith("https://github.com/"))
check("UID public", "releases@users.noreply.github.com" in config.GPG_KEY_UID)
check("gpg détecté", release_signing.is_available() is True)
check("homedir dédié", str(release_signing.signing_home()).endswith("gpg-signing"))
hint = release_signing.verification_hint()
check("commandes de vérification réelles", "gpg --verify" in hint and config.GPG_FINGERPRINT in hint)
wrong = TMP / "secret.txt"
wrong.write_text("x", encoding="utf-8")
try:
    release_signing.sign_asset(wrong)
    check("suffixe non release refusé", False)
except ValueError:
    check("suffixe non release refusé", True)
try:
    release_signing.sign_asset(TMP / "absent.exe")
    check("asset absent refusé", False)
except ValueError:
    check("asset absent refusé", True)
check("aucune clé privée générée", not list(release_signing.signing_home().glob("private-keys-v1.d/*")))
armored = release_signing.public_key_armored()
check("clé publique locale ou vide (honnête)", armored == "" or armored.startswith("-----BEGIN PGP"))

# ---------------------------------------------------------------------------
section("3. Fond photo persistant et contraste")
photo_black = TMP / "black.png"
photo_white = TMP / "white.png"
from PIL import Image  # noqa: E402

Image.new("RGB", (16, 16), (0, 0, 0)).save(photo_black)
Image.new("RGB", (16, 16), (255, 255, 255)).save(photo_white)
check("fond absent par défaut", settings.get_photo_background() == "")
check("URL distante refusée", settings.normalize_photo_background("https://x/y.png") == "")
check("format non image refusé", settings.normalize_photo_background(TMP / "x.exe") == "")
check("fichier inexistant refusé", settings.normalize_photo_background(TMP / "nope.png") == "")
check("photo valide acceptée", settings.normalize_photo_background(photo_black) == str(photo_black.resolve()))
settings.set_photo_background(photo_white)
check("photo persistée", settings.get_photo_background() == str(photo_white.resolve()))
black_lum = theme.image_luminance(photo_black)
white_lum = theme.image_luminance(photo_white)
check("luminance noire", black_lum is not None and black_lum < 0.05, str(black_lum))
check("luminance blanche", white_lum is not None and white_lum > 0.95, str(white_lum))
check("texte sombre sur fond clair", theme.photo_text_color(photo_white).lower() == "#171208")
check("texte clair sur fond sombre", theme.photo_text_color(photo_black).lower() == "#fff6df")
settings.set_photo_background("")

# ---------------------------------------------------------------------------
section("4. Updater avec release JSON factice (sans réseau)")
payload = b"installateur-factice" * 100
size = len(payload)
digest = hashlib.sha256(payload).hexdigest()
url = (
    "https://github.com/yousseftuto14/the-golden-clean/releases/download/"
    "v5.9.0/Installateur%20The%20Golden%20Clean.exe"
)


def release_json(**overrides):
    asset = {
        "name": "Installateur The Golden Clean.exe",
        "size": size,
        "digest": "sha256:" + digest,
        "browser_download_url": url,
    }
    asset.update(overrides.pop("asset", {}))
    data = {
        "tag_name": "v5.9.0", "draft": False, "prerelease": False,
        "body": "Notes", "html_url": "https://github.com/yousseftuto14/the-golden-clean/releases/tag/v5.9.0",
        "assets": [asset],
    }
    data.update(overrides)
    return json.dumps(data).encode("utf-8")


urllib.request.urlopen = lambda request, timeout=None: FakeResponse(release_json())
stable = updater.check_latest()
check("release stable acceptée", stable is not None and stable["version"] == "5.9.0")
check("taille réelle conservée", bool(stable) and stable["size"] == size)
check("SHA-256 extrait", bool(stable) and stable["sha256"] == digest)
urllib.request.urlopen = lambda request, timeout=None: FakeResponse(release_json(prerelease=True))
check("pré-release refusée", updater.check_latest() is None)
urllib.request.urlopen = lambda request, timeout=None: FakeResponse(release_json(draft=True))
check("draft refusé", updater.check_latest() is None)
urllib.request.urlopen = lambda request, timeout=None: FakeResponse(release_json(tag_name="v5.9.0-beta.1"))
check("bêta refusée", updater.check_latest() is None)
urllib.request.urlopen = lambda request, timeout=None: FakeResponse(release_json(asset={"digest": ""}))
check("SHA-256 absent refusé", updater.check_latest() is None)
urllib.request.urlopen = lambda request, timeout=None: FakeResponse(
    release_json(asset={"browser_download_url": "http://example.test/a.exe"})
)
check("HTTP non sécurisé refusé", updater.check_latest() is None)
check("stable > bêta à tronc égal", updater._version_key("5.8.0") > updater._version_key("5.8.0-beta.1"))
try:
    updater._safe_asset_name("..\\evil.exe")
    check("traversée refusée", False)
except ValueError:
    check("traversée refusée", True)

urllib.request.urlopen = lambda request, timeout=None: FakeResponse(payload)
installer_path = updater.download_release(stable)
check("téléchargement atomique", installer_path.is_file() and installer_path.stat().st_size == size)
check("nom d'asset sûr", installer_path.name == "Installateur The Golden Clean.exe")
check("pas de .part résiduel", not list(updater.UPDATE_DIR.glob("*.part")))
records = updater.load_update_history()
check("historique enregistré", len(records) == 1 and records[0]["sha256"] == digest)
check("état téléchargé", records[0]["state"] == "Téléchargé")

real_ctypes = updater.ctypes
updater.ctypes = SimpleNamespace(
    windll=SimpleNamespace(shell32=SimpleNamespace(ShellExecuteW=lambda *args: 42))
)
check("installateur lancé après vérification", updater.launch_installer(installer_path, stable) is True)
check("état installation lancée", updater.load_update_history()[0]["state"] == "Installation lancée")
outside = TMP / "evil.exe"
outside.write_bytes(payload)
check("installateur hors dossier refusé", updater.launch_installer(outside) is False)
updater.ctypes = real_ctypes
collected = updater.collect_update_history(compute_hashes=False)
check("historique consolidé sans doublon", len(collected) == 1, str(collected))
urllib.request.urlopen = REAL_URLopen

# ---------------------------------------------------------------------------
section("5. Non-régression UI (12 onglets, 4 thèmes, FR/AR, fond photo)")
from youssef_tuto14 import app as app_module  # noqa: E402

app_module.updater.check_latest = lambda *a, **k: None
app_module.TheGoldenCleanApp._check_updates = lambda self: None
app_module.notifications.notify = lambda *a, **k: True
for name in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel"):
    setattr(app_module.messagebox, name, lambda *a, **k: False)
settings.set_appearance("Light")
settings.set_language("fr")
app = app_module.TheGoldenCleanApp()


def pump(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        time.sleep(0.01)


pump(0.3)
check("12 onglets construits", len(app.views) == 12, str(len(app.views)))
for attribute in ("gpg_status_label", "photo_preview_label", "update_history_list",
                  "update_release_button", "dev_gpg_status"):
    check(f"widget 5.6.0 : {attribute}", getattr(app, attribute, None) is not None)
def contains_text(widget, needle: str) -> bool:
    try:
        if needle in str(widget.cget("text")):
            return True
    except Exception:
        pass
    return any(contains_text(child, needle) for child in widget.winfo_children())


check("empreinte visible dans À propos", contains_text(app.views["about"], config.GPG_FINGERPRINT))
settings.set_photo_background(photo_white)
app._apply_photo_background()
check("fond photo appliqué", len(app.photo_canvas.find_all()) > 0)
app._remove_photo_background()
check("fond photo retiré", settings.get_photo_background() == "" and not app.photo_canvas.find_all())
for mode in ("Light", "Dark", "Night", "Custom"):
    theme.apply_theme(mode, persist=False)
    pump(0.05)
    check(f"thème {mode} : 12 onglets", len(app.views) == 12 and config.APPEARANCE == mode)
for lang in ("ar", "fr"):
    i18n.set_language(lang)
    pump(0.05)
    check(f"langue {lang} conservée", app.language == lang and len(app.views) == 12)
app._on_close()
settings.set_appearance("Light")
settings.set_language("fr")
shutil.rmtree(TMP, ignore_errors=True)

print(f"\nTotal : {CHECKS} vérifications, {len(FAILURES)} échec(s).")
for failure in FAILURES:
    print(f"  - {failure}")
sys.exit(1 if FAILURES else 0)
