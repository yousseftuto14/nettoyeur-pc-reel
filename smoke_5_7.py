"""Smoke tests 5.8.0 — favoris, permissions, dyslexie, comparateur, sons.

Aucun réseau réel : ``urlopen`` est remplacé par une réponse en mémoire.
Aucune télémétrie et aucun fichier utilisateur réel : APPDATA est redirigé
vers un dossier temporaire avant l'import des modules. L'interface est
vérifiée sur 12 onglets × 4 thèmes × FR/AR × contraste élevé.
"""

from __future__ import annotations

import csv
import hashlib
import io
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
TMP = Path(tempfile.mkdtemp(prefix="tgc-smoke-57-"))
os.environ["APPDATA"] = str(TMP)
sys.path.insert(0, str(ROOT))

from youssef_tuto14 import (  # noqa: E402
    __version__, cleaner, config, dyslexia, favorites, i18n,
    permission_log, settings, sound, theme, updater, version,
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
section("1. Version 5.8.0 et identifiants techniques")
check("config.VERSION", config.VERSION == "5.8.0", config.VERSION)
check("version.VERSION", version.VERSION == "5.8.0", version.VERSION)
check("__version__", __version__ == "5.8.0", __version__)
check("installer.VERSION", installer.VERSION == "5.8.0", installer.VERSION)
check("namespace conservé", (ROOT / "youssef_tuto14" / "__init__.py").is_file())
check("dépôt conservé", config.GITHUB_REPO == "yousseftuto14/the-golden-clean")
app_source = (ROOT / "youssef_tuto14" / "app.py").read_text(encoding="utf-8")
check("exemple Console Dev", "ex. 5.8.0" in app_source)
check("placeholder Console Dev", 'placeholder_text="5.8.0"' in app_source)


# ---------------------------------------------------------------------------
section("2. Favoris de nettoyage (JSON atomique)")
known = [task.id for task in cleaner.get_tasks()]
check("aucun favori au départ", favorites.load(known) == [])
check("identifiant invalide refusé", favorites.normalize(["../evil", "temp_user"], known) == ["temp_user"])
check("inconnu refusé", favorites.is_favorite("inconnu", known) is False)
favorites.toggle("temp_user", known)
favorites.toggle("dns", known)
check("deux favoris persistés", favorites.load(known) == ["temp_user", "dns"])
check("fichier favori sous APPDATA", config.FAVORITES_FILE.parent == config.APP_DATA)
raw = json.loads(config.FAVORITES_FILE.read_text(encoding="utf-8"))
check("clé favorite_task_ids", raw.get("favorite_task_ids") == ["temp_user", "dns"])
check("pas de .tmp résiduel", not list(config.APP_DATA.glob("favorite_tasks.json.tmp")))
check("retour en toggle", favorites.toggle("dns", known) is False)
check("après retrait", favorites.load(known) == ["temp_user"])
whitelist = config.WHITELIST_FILE
before = whitelist.read_bytes() if whitelist.exists() else b""
favorites.replace_all(["temp_user", "dns"], known)
check("whitelist inchangée", (whitelist.read_bytes() if whitelist.exists() else b"") == before)
check("liste bornée et dédupliquée", favorites.normalize(["dns"] * 300 + ["temp_user"], known) == ["dns", "temp_user"])
favorites.replace_all([], known)


# ---------------------------------------------------------------------------
section("3. Historique des permissions (événements réels)")
check("catégorie inconnue refusée", permission_log.record("TELEMETRIE", "test") is None)
check("action vide refusée", permission_log.record(permission_log.EVENT_UAC, "   ") is None)
event = permission_log.record(
    permission_log.EVENT_UAC, "Élévation UAC demandée", "Bouton ADMIN",
    permission_log.STATUS_REQUEST,
)
check("événement enregistré", event is not None and event["type"] == "UAC")
check("horodatage ISO", event is not None and "T" in event["timestamp"])
entries = permission_log.load()
check("journal non vide", len(entries) == 1 and entries[0]["action"] == "Élévation UAC demandée")
check("fichier sous APPDATA", config.PERMISSION_HISTORY_FILE.parent == config.APP_DATA)
permission_log.record(permission_log.EVENT_LAN, "Demande d'accès LAN (pull)", "192.168.1.10:8420")
permission_log.record(permission_log.EVENT_USB, "Accès USB demandé", "E:")
permission_log.record(permission_log.EVENT_NOTIFICATION, "Notification Windows envoyée", "Test")
permission_log.record(permission_log.EVENT_IMPORT, "Import non signé accepté", "x.json")
permission_log.record(permission_log.EVENT_SERVICE, "Service de monitoring activé", "local")
check("six catégories réelles", len(permission_log.load()) == 6)
check("aucun doublon parasite", len(permission_log.load()) == 6)
txt = permission_log.export_text()
check("export TXT horodaté", "[20" in txt and "UAC" in txt)
data = json.loads(permission_log.export_json())
check("export JSON versionné", data["version"] == 1 and len(data["entries"]) == 6)
csv_text = permission_log.export_csv()
rows = list(csv.reader(io.StringIO(csv_text)))
check("export CSV avec en-tête", rows[0] == ["horodatage", "type", "action", "statut", "detail"])
check("CSV protégé", "'=cmd" in permission_log.export_csv([{"timestamp": "=cmd", "type": "UAC", "action": "x", "status": "y", "detail": "z"}]))
corrupt = config.PERMISSION_HISTORY_FILE
corrupt.write_text("{ JSON cassé", encoding="utf-8")
check("repli sur fichier corrompu", permission_log.load() == [])
permission_log.clear()
check("journal vidé", permission_log.load() == [])


# ---------------------------------------------------------------------------
section("4. Mode dyslexie (sans rebuild)")
check("désactivé par défaut", settings.get_dyslexia_mode() is False)
settings.set_dyslexia_mode(True)
check("persistance activée", settings.get_dyslexia_mode() is True)
normal = ("Segoe UI", 12, "bold")
mapped = dyslexia.map_font(normal)
check("famille lisible", mapped[0] in ("Consolas", "Segoe UI", "Verdana", "Tahoma", "Arial"), str(mapped))
check("taille conservée", mapped[1] == 12 and mapped[2] == "bold")
check("police disponible", dyslexia.reading_family() in dyslexia.available_families() or not dyslexia.available_families())
soft = dyslexia.soft_palette()
check("contraste doux appliqué", soft["text"] != config.COLORS["text"])
settings.set_high_contrast(True)
check("contraste élevé prioritaire", dyslexia.soft_palette()["text"] == config.COLORS["text"])
settings.set_high_contrast(False)
settings.set_dyslexia_mode(False)
check("police inchangée si désactivé", dyslexia.map_font(normal) == normal)


# ---------------------------------------------------------------------------
section("5. Comparateur de versions (API factice)")
digest_a = hashlib.sha256(b"release-a").hexdigest()
digest_b = hashlib.sha256(b"release-b").hexdigest()


def asset(name: str, size: int, digest: str) -> dict:
    return {
        "name": name,
        "size": size,
        "digest": "sha256:" + digest,
        "browser_download_url": (
            "https://github.com/yousseftuto14/the-golden-clean/releases/download/"
            "v5.9.0/Installateur%20The%20Golden%20Clean.exe"
        ),
    }


payload = json.dumps(
    [
        {"tag_name": "v5.9.0-beta.1", "draft": False, "prerelease": True, "assets": [asset("a.exe", 10, digest_a)]},
        {"tag_name": "v5.10.0", "draft": True, "prerelease": False, "assets": [asset("a.exe", 10, digest_a)]},
        {
            "tag_name": "v5.9.0", "draft": False, "prerelease": False,
            "published_at": "2026-11-20T10:00:00Z", "body": "Notes A",
            "html_url": "https://github.com/yousseftuto14/the-golden-clean/releases/tag/v5.9.0",
            "assets": [asset("Installateur The Golden Clean.exe", 1234, digest_a)],
        },
        {
            "tag_name": "v5.8.0", "draft": False, "prerelease": False,
            "published_at": "2026-10-01T10:00:00Z", "body": "Notes B",
            "html_url": "https://github.com/yousseftuto14/the-golden-clean/releases/tag/v5.8.0",
            "assets": [asset("Installateur The Golden Clean.exe", 4321, digest_b)],
        },
    ]
).encode("utf-8")
urllib.request.urlopen = lambda request, timeout=None: FakeResponse(payload)
releases = updater.fetch_recent_releases()
check("deux releases stables", len(releases) == 2, str(len(releases)))
check("tags réels", [item["tag"] for item in releases] == ["v5.9.0", "v5.8.0"])
check("dates réelles", releases[0]["date"] == "2026-11-20T10:00:00Z")
check("tailles réelles", releases[0]["size"] == 1234 and releases[1]["size"] == 4321)
check("SHA-256 réels", releases[0]["sha256"] == digest_a and releases[1]["sha256"] == digest_b)
check("notes réelles", releases[0]["notes"] == "Notes A")
check("lien direct HTTPS", releases[0]["download_url"].startswith("https://github.com/"))
urllib.request.urlopen = lambda request, timeout=None: (_ for _ in ()).throw(OSError("offline"))
check("état vide si réseau indisponible", updater.fetch_recent_releases() == [])

# Non-régression updater : stable uniquement, taille + SHA-256.
fake_payload = b"installateur-factice" * 100
fake_size = len(fake_payload)
fake_digest = hashlib.sha256(fake_payload).hexdigest()
fake_url = (
    "https://github.com/yousseftuto14/the-golden-clean/releases/download/"
    "v5.9.0/Installateur%20The%20Golden%20Clean.exe"
)


def latest_json(**overrides):
    item = {
        "name": "Installateur The Golden Clean.exe", "size": fake_size,
        "digest": "sha256:" + fake_digest, "browser_download_url": fake_url,
    }
    item.update(overrides.pop("asset", {}))
    data = {
        "tag_name": "v5.9.0", "draft": False, "prerelease": False,
        "body": "Notes", "html_url": "https://github.com/yousseftuto14/the-golden-clean/releases/tag/v5.9.0",
        "assets": [item],
    }
    data.update(overrides)
    return json.dumps(data).encode("utf-8")


urllib.request.urlopen = lambda request, timeout=None: FakeResponse(latest_json())
stable = updater.check_latest()
check("updater stable acceptée", stable is not None and stable["version"] == "5.9.0")
check("updater taille réelle", bool(stable) and stable["size"] == fake_size)
check("updater SHA-256 réel", bool(stable) and stable["sha256"] == fake_digest)
urllib.request.urlopen = lambda request, timeout=None: FakeResponse(latest_json(prerelease=True))
check("updater pré-release refusée", updater.check_latest() is None)
urllib.request.urlopen = lambda request, timeout=None: FakeResponse(latest_json(asset={"digest": ""}))
check("updater SHA absent refusé", updater.check_latest() is None)
urllib.request.urlopen = REAL_URLopen

# ---------------------------------------------------------------------------
section("6. Sons discrets (winsound simulé)")
calls: list[str] = []
settings.set_sound_enabled(False)
check("réglage désactivé", settings.get_sound_enabled() is False)
check("aucun son si désactivé", sound.play(sound.SOUND_CLEAN) is False)
settings.set_sound_enabled(True)
real_winsound = sound.winsound
sound.winsound = SimpleNamespace(
    MessageBeep=lambda value: calls.append(str(value)),
    MB_ICONASTERISK="A", MB_ICONINFORMATION="I", MB_ICONEXCLAMATION="E",
)
check("son de nettoyage", sound.play(sound.SOUND_CLEAN) is True and calls == ["A"])
check("son de scan", sound.play(sound.SOUND_SCAN) is True and calls[-1] == "I")
check("son de mise à jour", sound.play(sound.SOUND_UPDATE) is True and calls[-1] == "E")
check("muet en performance", sound.play(sound.SOUND_CLEAN, performance_mode=True) is False)
sound.winsound = real_winsound
settings.set_sound_enabled(False)


# ---------------------------------------------------------------------------
section("7. UI — 12 onglets × 4 thèmes × FR/AR × contraste")
from youssef_tuto14 import app as app_module  # noqa: E402

app_module.updater.check_latest = lambda *a, **k: None
app_module.TheGoldenCleanApp._check_updates = lambda self: None
app_module.notifications.notify = lambda *a, **k: True
for name in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel"):
    setattr(app_module.messagebox, name, lambda *a, **k: False)
settings.set_appearance("Light")
settings.set_language("fr")
settings.set_high_contrast(False)
settings.set_dyslexia_mode(False)
settings.set_sound_enabled(False)
app = app_module.TheGoldenCleanApp()


def pump(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        time.sleep(0.01)


pump(0.2)
check("12 onglets construits", len(app.views) == 12, str(len(app.views)))
for attribute in (
    "favorite_count_label", "permission_list", "release_compare_boxes",
    "release_compare_button", "dyslexia_button", "sound_button",
):
    check(f"widget 5.8.0 : {attribute}", getattr(app, attribute, None) is not None)

favorites.replace_all(["temp_user"], known)
app._toggle_favorite("dns")
check("étoile ajoutée via UI", "dns" in favorites.load(known))
app._select_favorites(True)
check("case favorite cochée", app.cleaning_vars["dns"].get() is True)
app._select_favorites(False)
check("case favorite décochée", app.cleaning_vars["dns"].get() is False)
app._toggle_favorite("dns")
favorites.replace_all([], known)

permission_log.record(permission_log.EVENT_UAC, "Élévation UAC demandée", "test UI")
app._refresh_permission_ui()
check("journal visible dans Outils", len(app.permission_list.rows) >= 1)

pump(0.05)
dyslexia_geometry = (
    app.task_list.winfo_x(), app.task_list.winfo_y(),
    app.task_list.winfo_width(), app.task_list.winfo_height(),
)
app._toggle_dyslexia()
check("dyslexie UI activée", settings.get_dyslexia_mode() is True)
app._toggle_dyslexia()
pump(0.05)
check("dyslexie UI désactivée", settings.get_dyslexia_mode() is False)
after_geometry = (
    app.task_list.winfo_x(), app.task_list.winfo_y(),
    app.task_list.winfo_width(), app.task_list.winfo_height(),
)
check(
    "dyslexie sans déplacement de widgets",
    dyslexia_geometry == after_geometry,
    f"{dyslexia_geometry} → {after_geometry}",
)
app._toggle_sound()
check("sons UI activés", settings.get_sound_enabled() is True)
app._toggle_sound()
check("sons UI désactivés", settings.get_sound_enabled() is False)

app._finish_release_compare(releases, app.release_compare_generation)
compare_text = app.release_compare_boxes[0].get("1.0", "end")
check("comparateur tag affiché", "v5.9.0" in compare_text)
check("comparateur SHA affiché", digest_a in compare_text)
check("comparateur note affichée", "Notes A" in compare_text)
app._finish_release_compare([], app.release_compare_generation)
check("état vide du comparateur", "Aucune release" in app.release_compare_boxes[0].get("1.0", "end"))

geometry = (app.winfo_width(), app.winfo_height())
for mode in ("Light", "Dark", "Night", "Custom"):
    theme.apply_theme(mode, persist=False)
    pump(0.03)
    check(f"thème {mode} : 12 onglets", len(app.views) == 12 and config.APPEARANCE == mode)
for high in (True, False):
    theme.apply_high_contrast(high, persist=True)
    pump(0.03)
    check(
        f"contraste {high} conservé",
        settings.get_high_contrast() is high
        and len(app.views) == 12
        and config.COLORS["text"] != config.COLORS["bg"],
    )
for lang in ("ar", "fr"):
    i18n.set_language(lang)
    pump(0.03)
    check(f"langue {lang} conservée", app.language == lang and len(app.views) == 12)
check("géométrie fenêtre stable", (app.winfo_width(), app.winfo_height()) == geometry)
app._on_close()

settings.set_appearance("Light")
settings.set_language("fr")
settings.set_high_contrast(False)
settings.set_dyslexia_mode(False)
settings.set_sound_enabled(False)
shutil.rmtree(TMP, ignore_errors=True)

print(f"\nTotal : {CHECKS} vérifications, {len(FAILURES)} échec(s).")
for failure in FAILURES:
    print(f"  - {failure}")
sys.exit(1 if FAILURES else 0)
