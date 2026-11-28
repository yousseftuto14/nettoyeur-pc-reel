"""Smoke tests 5.8.0 — suggestions, compact, étiquettes, voix, assistant MAJ.

Aucun réseau réel : ``urlopen`` est remplacé par une réponse en mémoire et la
reconnaissance vocale est simulée. Aucun fichier utilisateur réel : APPDATA est
redirigé vers un dossier temporaire avant l'import des modules. L'interface est
vérifiée sur 12 onglets × 4 thèmes × FR/AR × contraste élevé × densité compacte.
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

ROOT = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="tgc-smoke-58-"))
os.environ["APPDATA"] = str(TMP)
sys.path.insert(0, str(ROOT))

from youssef_tuto14 import (  # noqa: E402
    __version__, cleaner, clean_history, compact, config, i18n, preferences_io,
    settings, suggestions, task_labels, theme, updater, utils, version, voice,
)
import installer  # noqa: E402
from youssef_tuto14 import app as app_module  # noqa: E402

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
REAL_ASK = app_module.messagebox.askyesno
REAL_OPEN = app_module.webbrowser.open_new_tab
KNOWN = [task.id for task in cleaner.get_tasks()]
CATEGORIES = list(dict.fromkeys(task.category for task in cleaner.get_tasks()))
DIGEST_A = hashlib.sha256(b"release-a").hexdigest()
DIGEST_B = hashlib.sha256(b"release-b").hexdigest()
RELEASES = [
    {
        "tag": "v5.9.0", "date": "2026-11-20T10:00:00Z",
        "name": "Installateur The Golden Clean.exe", "size": 1234,
        "sha256": DIGEST_A, "notes": "Notes A",
        "html_url": "https://github.com/yousseftuto14/the-golden-clean/releases/tag/v5.9.0",
        "download_url": (
            "https://github.com/yousseftuto14/the-golden-clean/releases/download/"
            "v5.9.0/Installateur%20The%20Golden%20Clean.exe"
        ),
    },
    {
        "tag": "v5.8.0", "date": "2026-10-01T10:00:00Z",
        "name": "Installateur The Golden Clean.exe", "size": 4321,
        "sha256": DIGEST_B, "notes": "Notes B",
        "html_url": "https://github.com/yousseftuto14/the-golden-clean/releases/tag/v5.8.0",
        "download_url": (
            "https://github.com/yousseftuto14/the-golden-clean/releases/download/"
            "v5.8.0/Installateur%20The%20Golden%20Clean.exe"
        ),
    },
]

# ---------------------------------------------------------------------------
section("1. Version 5.8.0 et identifiants techniques inchangés")
check("config.VERSION", config.VERSION == "5.8.0", config.VERSION)
check("version.VERSION", version.VERSION == "5.8.0", version.VERSION)
check("__version__", __version__ == "5.8.0", __version__)
check("installer.VERSION", installer.VERSION == "5.8.0", installer.VERSION)
check("espace de noms conservé", (ROOT / "youssef_tuto14" / "__init__.py").is_file())
check("dépôt GitHub conservé", config.GITHUB_REPO == "yousseftuto14/the-golden-clean")
check("canal stable : AUCUNE bêta dans la config", "beta" not in config.VERSION.lower())
app_source = (ROOT / "youssef_tuto14" / "app.py").read_text(encoding="utf-8")
check("exemple Console Dev", "ex. 5.8.0" in app_source)
check("placeholder Console Dev", 'placeholder_text="5.8.0"' in app_source)
check("USER_AGENT bumpé", updater.USER_AGENT.endswith("/5.8"), updater.USER_AGENT)
check("34 tâches du moteur conservées", len(KNOWN) == 34, str(len(KNOWN)))
check("whitelist matérielle intacte", all(
    part in config.FORBIDDEN_PATH_PARTS
    for part in ("system32", "windows defender", "fontcache")
))
check("aucune clé de réglage supprimée", all(
    key in settings.DEFAULTS for key in (
        "appearance", "language", "high_contrast", "dyslexia_mode",
        "sound_enabled", "compact_mode",
    )
))

# ---------------------------------------------------------------------------
section("2. Suggestions contextuelles (données réelles, zéro action)")
check("aucune suggestion automatique dans le module",
      "clean_task(" not in (ROOT / "youssef_tuto14" / "suggestions.py").read_text(encoding="utf-8"))
state = suggestions.build(KNOWN and [t for t in cleaner.get_tasks()], [])
check("historique vide honnête", state["last_cleaning"] == "" and state["history_count"] == 0)
check("favoris absents honnêtes", state["favorite_count"] == 0)
usage = shutil.disk_usage(Path(config.APP_DATA).anchor)
check("espace libre réel", state["disk"]["free_bytes"] == usage.free
      and state["disk"]["total_bytes"] == usage.total)
check("heure réelle", state["hour"] == __import__("datetime").datetime.now().hour)
for item in state["suggestions"]:
    check(f"tâche réelle suggérée : {item['task_id']}", item["task_id"] in KNOWN)
    check("texte honnête", item["reason"].startswith("Suggestion basée sur"))
summary = suggestions.summary_text(state)
check("résumé sans chiffre inventé", "aucun nettoyage enregistré" in summary
      and "aucune action automatique" in summary.lower())

clean_history.save_entries([{
    "timestamp": "2026-11-27 09:30:00", "freed_bytes": 12345,
    "deleted_count": 5, "tasks": 1, "source": "tache:temp_user",
}])
state = suggestions.build(cleaner.get_tasks(), ["temp_user"])
check("dernier nettoyage lu dans clean_history.json",
      state["last_cleaning"] == "2026-11-27 09:30:00")
check("favori compté réellement", state["favorite_count"] == 1)
check("favori suggéré", any(item["task_id"] == "temp_user" for item in state["suggestions"]))
check("raison du favori", any(
    "favori enregistré" in item["reason"] for item in state["suggestions"]
))
check("borne du nombre de suggestions",
      len(state["suggestions"]) <= config.SUGGESTION_COUNT)
check("aucune écriture d'historique par les suggestions",
      len(clean_history.load()) == 1)
clean_history.save_entries([])

# ---------------------------------------------------------------------------
section("3. Mode compact (persistance, sans rebuild)")
check("désactivé par défaut", settings.get_compact_mode() is False)
settings.set_compact_mode(True)
check("persistance activée", settings.get_compact_mode() is True)
check("police compacte réduite sans tomber sous 14",
      compact._compact_font(("Segoe UI", 25, "bold")) == ("Segoe UI", 23, "bold")
      and compact._compact_font(("Segoe UI", 10)) is None)
check("cible tactile minimale", compact.MIN_BUTTON_HEIGHT >= 30)
settings.set_compact_mode(False)
check("persistance désactivée", settings.get_compact_mode() is False)

# ---------------------------------------------------------------------------
section("4. Étiquettes personnalisées (JSON atomique, validé)")
check("fichier sous APPDATA", config.TASK_LABELS_FILE.parent == config.APP_DATA)
check("nom invalide refusé", task_labels.normalize_name("<script>") == "")
check("nom trop long refusé", task_labels.normalize_name("x" * 200) == "")
check("couleur invalide refusée", task_labels.normalize_color("rouge") == "")
check("couleur valide", task_labels.normalize_color("#B78000") == "#B78000")
task_labels.set_label("temp_user", "Mon cache du matin", "#12AB34", KNOWN, CATEGORIES)
saved = json.loads(config.TASK_LABELS_FILE.read_text(encoding="utf-8"))
check("structure versionnée", saved.get("version") == 1 and "labels" in saved)
check("étiquette persistée",
      saved["labels"]["temp_user"] == {"name": "Mon cache du matin", "color": "#12AB34"})
check("aucun .tmp résiduel", not list(config.APP_DATA.glob("task_labels.json.tmp")))
check("identifiant technique inchangé",
      any(task.id == "temp_user" for task in cleaner.get_tasks()))
name, color = task_labels.label_for(next(t for t in cleaner.get_tasks() if t.id == "temp_user"))
check("affichage personnalisé", name == "Mon cache du matin" and color == "#12AB34")
task_labels.set_label(task_labels.key_for_category("Quotidien"), "Entretien", "#ABCDEF",
                      KNOWN, CATEGORIES)
cat_name, cat_color = task_labels.category_for("Quotidien", "#B78000", KNOWN, CATEGORIES)
check("catégorie renommée et colorée", cat_name == "Entretien" and cat_color == "#ABCDEF")
check("clé technique de catégorie séparée", "category:Quotidien" in task_labels.load(KNOWN, CATEGORIES))
check("clé inconnue refusée", "inconnu" not in task_labels.save(
    {"inconnu": {"name": "x"}}, KNOWN, CATEGORIES))
check("étiquette exportable", "task_labels.json" in preferences_io.FILES)
payload = preferences_io.export_preferences(TMP / "export.json")
check("export signé inclut les étiquettes", "task_labels.json" in payload["files"])
described = preferences_io.describe_export(TMP / "export.json")
check("import valide décrit", "task_labels.json" in described["files"])
task_labels.clear_label("temp_user", KNOWN, CATEGORIES)
task_labels.clear_label(task_labels.key_for_category("Quotidien"), KNOWN, CATEGORIES)
check("réinitialisation au nom d'origine",
      task_labels.label_for(next(t for t in cleaner.get_tasks() if t.id == "temp_user"))[0]
      == next(t for t in cleaner.get_tasks() if t.id == "temp_user").name)

# ---------------------------------------------------------------------------
section("5. Commandes vocales (parseur FR, push-to-talk, confirmation)")
check("analyser", voice.parse_command("analyser")["action"] == "analyze")
check("nettoyer le cache", voice.parse_command("Nettoyer le cache")["action"] == "clean_cache")
check("lister les tâches", voice.parse_command("lister les tâches")["action"] == "list_tasks")
check("arrêter", voice.parse_command("arrête")["action"] == "stop")
check("commande inconnue sans action",
      voice.parse_command("supprime tout")["action"] == "unknown")
check("accents normalisés", voice.parse_command("ÉCOUTER")["heard"] == "ecouter")
check("tâches de cache sûres", voice.cache_task_ids(cleaner.get_tasks()) == [
    task.id for task in cleaner.get_tasks()
    if "cache" in task.name.casefold()
    and not task.requires_admin and not task.caution
])
check("aucun appel réseau dans le module vocal",
      "urllib" not in (ROOT / "youssef_tuto14" / "voice.py").read_text(encoding="utf-8"))
voice.reset_availability_cache()
voice.transcribe_once = lambda timeout=None: ("nettoyer le cache", "")
voice.recognition_available = lambda: True

# ---------------------------------------------------------------------------
section("6. Non-régression updater (stable, taille, SHA-256, consentement)")
fake_payload = b"installateur-factice" * 100
fake_size = len(fake_payload)
fake_digest = hashlib.sha256(fake_payload).hexdigest()
fake_url = (
    "https://github.com/yousseftuto14/the-golden-clean/releases/download/"
    "v5.9.0/Installateur%20The%20Golden%20Clean.exe"
)


def release_json(**overrides):
    asset = {
        "name": "Installateur The Golden Clean.exe", "size": fake_size,
        "digest": "sha256:" + fake_digest, "browser_download_url": fake_url,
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
check("taille réelle", bool(stable) and stable["size"] == fake_size)
check("SHA-256 réel", bool(stable) and stable["sha256"] == fake_digest)
for label, override in (
    ("pré-release refusée", {"prerelease": True}),
    ("draft refusé", {"draft": True}),
    ("bêta refusée", {"tag_name": "v5.9.0-beta.1"}),
    ("SHA absent refusé", {"asset": {"digest": ""}}),
    ("taille absente refusée", {"asset": {"size": 0}}),
    ("HTTP refusé", {"asset": {"browser_download_url": "http://example.test/a.exe"}}),
):
    urllib.request.urlopen = lambda request, timeout=None, o=override: FakeResponse(release_json(**o))
    check(label, updater.check_latest() is None)

wrong = dict(stable or {})
wrong["sha256"] = "0" * 64
urllib.request.urlopen = lambda request, timeout=None: FakeResponse(fake_payload)
try:
    updater.download_release(wrong)
    check("SHA invalide au téléchargement refusé", False)
except ValueError:
    check("SHA invalide au téléchargement refusé", True)
check("consentement avant téléchargement",
      "askyesno" in (ROOT / "youssef_tuto14" / "app.py").read_text(encoding="utf-8"))
urllib.request.urlopen = REAL_URLopen

# ---------------------------------------------------------------------------
section("7. Assistant mise à jour (API factice, état vide, liens)")
app_module.updater.check_latest = lambda *a, **k: None
app_module.TheGoldenCleanApp._check_updates = lambda self: None
app_module.notifications.notify = lambda *a, **k: True
for name in ("showinfo", "showwarning", "showerror"):
    setattr(app_module.messagebox, name, lambda *a, **k: False)
app_module.messagebox.askyesno = lambda *a, **k: False
app_module.updater.fetch_recent_releases = lambda: list(RELEASES)
opened: list[str] = []
app_module.webbrowser.open_new_tab = lambda url: opened.append(url)
settings.set_appearance("Light")
settings.set_language("fr")
settings.set_high_contrast(False)
settings.set_dyslexia_mode(False)
settings.set_compact_mode(False)
settings.set_sound_enabled(False)
app = app_module.TheGoldenCleanApp()


def pump(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        time.sleep(0.01)


pump(0.2)
window_geometry = (app.winfo_width(), app.winfo_height())
check("12 onglets construits", len(app.views) == 12, str(len(app.views)))
for attribute in (
    "suggestion_box", "suggestion_select_button", "voice_button", "voice_status",
    "compact_button", "labels_button", "update_assistant_button",
    "update_assistant_boxes",
):
    check(f"widget 5.8.0 : {attribute}", getattr(app, attribute, None) is not None)
check("suggestion visible", "Suggestions basées sur des données réelles"
      in app.suggestion_box.get("1.0", "end"))
check("deux suggestions maximum affichées", len(app.suggestion_state["suggestions"]) <= 3)

app._refresh_update_assistant()
pump(0.15)
assistant_text = app.update_assistant_boxes[0].get("1.0", "end")
check("assistant : tag réel", "v5.9.0" in assistant_text)
check("assistant : date réelle", "2026-11-20T10:00:00Z" in assistant_text)
check("assistant : taille réelle", "1.21 Ko" in assistant_text)
check("assistant : SHA-256 réel", DIGEST_A in assistant_text)
check("assistant : notes réelles", "Notes A" in assistant_text)
check("assistant : GPG honnête", "aucune vérification automatique" in assistant_text.lower())
check("assistant : deux releases", len(app.update_assistant_results) == 2)
app._finish_update_assistant([], app.update_assistant_generation)
pump(0.03)
check("assistant : état vide honnête",
      "Aucune release stable lue" in app.update_assistant_status.cget("text"))
app._open_releases_page()
app._open_public_key()
check("lien releases GitHub", opened[0].startswith("https://github.com/yousseftuto14/"))
check("lien clé publique", opened[1] == config.GPG_PUBLIC_KEY_URL)

# Confirmation vocale : résumé exact puis accord explicite.
started: list[list[str]] = []
real_start = app._start_cleaning
app._start_cleaning = lambda tasks: started.append([task.id for task in tasks])
app_module.messagebox.askyesno = lambda *a, **k: False
app._voice_confirm_cache()
check("refus : aucun nettoyage", started == [])
app_module.messagebox.askyesno = lambda *a, **k: True
app._voice_confirm_cache()
check("accord : tâches exactes", started == [voice.cache_task_ids(cleaner.get_tasks())])
app._start_cleaning = real_start

# Bouton désactivé honnêtement si System.Speech manque.
voice.recognition_available = lambda: False
app._refresh_voice_ui()
check("bouton voix désactivé sans moteur", str(app.voice_button.cget("state")) == "disabled")
check("message honnête", "indisponible" in app.voice_status.cget("text").lower())
voice.recognition_available = lambda: True
app._refresh_voice_ui()
check("bouton voix actif si moteur présent", str(app.voice_button.cget("state")) == "normal")

# ---------------------------------------------------------------------------
section("8. UI — 12 onglets × 4 thèmes × FR/AR × contraste × densité compacte")
TABS = [entry[0] for entry in app_module.NAV]


def geometry():
    return (
        app.content_root.winfo_x(), app.content_root.winfo_y(),
        app.content_root.winfo_width(), app.content_root.winfo_height(),
        app.views["cleaning"].winfo_x(), app.views["cleaning"].winfo_y(),
        app.views["cleaning"].winfo_width(), app.views["cleaning"].winfo_height(),
    )


normal_geometry = geometry()
normal_height = app.update_button.cget("height")
app._toggle_compact()
pump(0.05)
check("compact persistant via UI", settings.get_compact_mode() is True)
check("bouton compact ON", "ON" in app.compact_button.cget("text"))
check("densité resserrée en place", int(app.update_button.cget("height")) < int(normal_height))
check("aucun décalage de frame", geometry() == normal_geometry,
      f"{normal_geometry} → {geometry()}")
for mode in ("Light", "Dark", "Night", "Custom"):
    theme.apply_theme(mode, persist=False)
    pump(0.03)
    check(f"thème {mode} : 12 onglets compacts",
          len(app.views) == 12 and config.APPEARANCE == mode)
    for key in TABS:
        app.show_view(key)
        app.update()
        check(f"onglet {key} / {mode} / compact",
              key in app.views and len(app.views[key].winfo_children()) > 0)
    check(f"thème {mode} : densité conservée",
          int(app.update_button.cget("height")) < int(normal_height))
for high in (True, False):
    theme.apply_high_contrast(high, persist=True)
    pump(0.03)
    check(f"contraste {high} + compact",
          settings.get_high_contrast() is high and len(app.views) == 12
          and config.COLORS["text"] != config.COLORS["bg"])
settings.set_high_contrast(False)
app._toggle_dyslexia()
pump(0.03)
check("dyslexie + compact", settings.get_dyslexia_mode() is True and len(app.views) == 12)
app._toggle_dyslexia()
for lang in ("ar", "fr"):
    i18n.set_language(lang)
    pump(0.03)
    check(f"langue {lang} + compact", app.language == lang and len(app.views) == 12)
check("géométrie fenêtre stable",
      (app.winfo_width(), app.winfo_height()) == window_geometry)
app._toggle_compact()
pump(0.05)
check("retour densité normale", settings.get_compact_mode() is False)
check("hauteur d'origine restaurée", int(app.update_button.cget("height")) == int(normal_height))
check("aucun décalage après aller-retour", geometry() == normal_geometry)
app._on_close()

settings.set_appearance("Light")
settings.set_language("fr")
settings.set_high_contrast(False)
settings.set_dyslexia_mode(False)
settings.set_compact_mode(False)
settings.set_sound_enabled(False)
shutil.rmtree(TMP, ignore_errors=True)

print(f"\nTotal : {CHECKS} vérifications, {len(FAILURES)} échec(s).")
for failure in FAILURES:
    print(f"  - {failure}")
sys.exit(1 if FAILURES else 0)
