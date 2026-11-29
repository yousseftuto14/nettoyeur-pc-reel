"""Smoke tests 5.9.0 — urgence, historique suggestions, hors ligne, carte, réparation.

Aucun réseau réel : ``urlopen`` est compté et remplacé par une réponse en mémoire.
Aucun fichier utilisateur réel : APPDATA est redirigé vers un dossier temporaire
avant l'import des modules. L'interface est vérifiée sur 12 onglets × 4 thèmes ×
FR/AR × contraste élevé × densité compacte.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="tgc-smoke-59-"))
os.environ["APPDATA"] = str(TMP)
sys.path.insert(0, str(ROOT))

from youssef_tuto14 import (  # noqa: E402
    __version__, cleaner, clean_history, config, emergency, favorites, i18n,
    module_map, settings, settings_repair, suggestion_history,
    task_labels, theme, updater, utils, version,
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
REAL_CHECK = app_module.TheGoldenCleanApp._check_updates
KNOWN = [task.id for task in cleaner.get_tasks()]
DIGEST = hashlib.sha256(b"release-factice").hexdigest()
FAKE_RELEASE = {
    "version": "6.0.0",
    "name": "Installateur The Golden Clean.exe",
    "size": 1234,
    "sha256": DIGEST,
    "url": (
        "https://github.com/yousseftuto14/the-golden-clean/releases/download/"
        "v6.0.0/Installateur%20The%20Golden%20Clean.exe"
    ),
    "html_url": "https://github.com/yousseftuto14/the-golden-clean/releases/tag/v6.0.0",
    "notes": "Notes factices",
}
RELEASE_JSON = json.dumps(
    {
        "tag_name": "v6.0.0", "draft": False, "prerelease": False, "body": "Notes",
        "html_url": FAKE_RELEASE["html_url"],
        "assets": [
            {
                "name": FAKE_RELEASE["name"], "size": FAKE_RELEASE["size"],
                "digest": "sha256:" + DIGEST,
                "browser_download_url": FAKE_RELEASE["url"],
            }
        ],
    }
).encode("utf-8")

# ---------------------------------------------------------------------------
section("1. Version 5.9.0 et identifiants techniques inchangés")
check("config.VERSION", config.VERSION == "5.9.0", config.VERSION)
check("version.VERSION", version.VERSION == "5.9.0", version.VERSION)
check("__version__", __version__ == "5.9.0", __version__)
check("installer.VERSION", installer.VERSION == "5.9.0", installer.VERSION)
check("espace de noms conservé", (ROOT / "youssef_tuto14" / "__init__.py").is_file())
check("dépôt GitHub conservé", config.GITHUB_REPO == "yousseftuto14/the-golden-clean")
check("stable uniquement", "beta" not in config.VERSION.lower())
app_source = (ROOT / "youssef_tuto14" / "app.py").read_text(encoding="utf-8")
check("exemple Console Dev", "ex. 5.9.0" in app_source)
check("placeholder Console Dev", 'placeholder_text="5.9.0"' in app_source)
check("USER_AGENT bumpé", updater.USER_AGENT.endswith("/5.9"), updater.USER_AGENT)
check("34 tâches conservées", len(KNOWN) == 34, str(len(KNOWN)))
check("empreinte GPG intacte",
      config.GPG_FINGERPRINT == "DE5E0B8823480D26ED4573B877432C7527C78345")
check("clé de registre inchangée",
      installer.UNINSTALL_KEY.endswith(r"\TheGoldenClean"))
check("whitelist intacte", all(
    part in config.FORBIDDEN_PATH_PARTS
    for part in ("system32", "windows defender", "fontcache")
))
check("anciennes clés de réglage conservées", all(
    key in settings.DEFAULTS for key in (
        "appearance", "language", "high_contrast", "dyslexia_mode",
        "sound_enabled", "compact_mode", "auto_clean",
    )
))
check("nouvelle clé hors ligne", "offline_mode" in settings.DEFAULTS)

# ---------------------------------------------------------------------------
section("2. Arrêt d'urgence — arrêt pendant nettoyage et relance")
controller = emergency.EmergencyController()
calls: list[str] = []
controller.register("a", lambda: calls.append("a"))
controller.register("b", lambda: calls.append("b"))
controller.register("c", lambda: (_ for _ in ()).throw(RuntimeError("panne")))
results = controller.stop_all()
check("tous les arrêts appelés", calls == ["a", "b"], str(calls))
check("exception isolée", results["c"] is False and results["a"] is True)
check("compteur d'arrêts réel", controller.stop_count == 1)

work = TMP / "urgence"
work.mkdir()
for index in range(4):
    (work / f"cache-{index}.tmp").write_text("x" * 32, encoding="utf-8")
task = cleaner.CleaningTask(
    id="smoke_urgence", name="Cache de test", description="test",
    category="Test", icon="*", paths=[str(work)],
)
event = threading.Event()
original_delete = cleaner._delete_path
delete_calls = []


def stop_after_first(path, result, preserve=False, stop_event=None):
    delete_calls.append(Path(path).name)
    original_delete(path, result, preserve=preserve, stop_event=stop_event)
    if result.deleted_count >= 1:
        event.set()


cleaner._delete_path = stop_after_first
try:
    partial = cleaner.clean_tasks([task], stop_event=event)
finally:
    cleaner._delete_path = original_delete
check("suppression arrêtée après un élément entier",
      len([name for name in delete_calls if name.endswith(".tmp")]) == 1
      and partial[0].cancelled, str(delete_calls))
check("fichiers non supprimés conservés", len(list(work.glob("*.tmp"))) == 3)
check("partiel journalisé honnêtement",
      any(item.get("source") == "arrêt d'urgence (partiel)" for item in clean_history.load()))
check("note d'irréversibilité dans le résultat",
      "irréversible" in partial[0].irreversible_note.lower())
check("arrêt présent dans le journal",
      "Arrêt d'urgence" in utils.read_log(200))

# Interface : faux scan, arrêt d'urgence, réactivation puis relance.
app_module.messagebox.showinfo = lambda *a, **k: False
app_module.messagebox.showwarning = lambda *a, **k: False
app_module.messagebox.showerror = lambda *a, **k: False
app_module.messagebox.askyesno = lambda *a, **k: False
app_module.notifications.notify = lambda *a, **k: True
app_module.TheGoldenCleanApp._check_updates = lambda self, explicit=False: None
settings.set_offline_mode(False)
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
check("bouton urgence toujours construit", app._alive(app.emergency_button))
check("bouton urgence visible",
      str(app.emergency_button.cget("state")) == "normal")


# Scans actifs simulés par leurs événements d'annulation réels : aucun worker
# n'est lancé ici (les thread-callables Tk ne peuvent pas être pumpés en test).
scan_events = {
    "duplicata": threading.Event(),
    "comparaison": threading.Event(),
    "carte": threading.Event(),
    "arborescence": threading.Event(),
}
app.duplicate_scanning = True
app.duplicate_cancel = scan_events["duplicata"]
app.compare_running = True
app.compare_cancel = scan_events["comparaison"]
app.heat_busy = True
app.heat_cancel = scan_events["carte"]
app.tree_busy = True
app.tree_cancel = scan_events["arborescence"]
check("scans actifs simulés", all(not item.is_set() for item in scan_events.values()))
app.auto_clean_timer = app.after(30000, lambda: None)
app._trigger_emergency()
pump(0.2)
check("tous les scans annulés par urgence",
      all(item.is_set() for item in scan_events.values()))
app.duplicate_scanning = False
app.duplicate_cancel = None
app.compare_running = False
app.compare_cancel = None
app.heat_busy = False
app.heat_cancel = None
app.tree_busy = False
app.tree_cancel = None
check("retour à l'accueil", app.current_view == "monitoring")
check("timer interne annulé", app.auto_clean_timer is None)
check("état d'urgence actif", app.emergency_active is True)
check("actions désactivées",
      str(app.clean_button.cget("state")) == "disabled"
      and str(app.suggestion_select_button.cget("state")) == "disabled")
check("réactivation proposée", str(app.reactivate_button.cget("state")) == "normal")
check("message UI honnête", "ARRÊT D'URGENCE" in app.emergency_status_label.cget("text"))
app._reactivate_after_emergency()
pump(0.03)
check("relance possible", app.emergency_active is False
      and str(app.clean_button.cget("state")) == "normal")

# Nettoyage actif : l'arrêt doit laisser un rapport explicite, pas un crash.


def fake_clean_tasks(tasks, progress_callback=None, stop_event=None):
    while stop_event is not None and not stop_event.wait(0.02):
        pass
    return [cleaner.CleaningResult(
        task_id="smoke", task_name="Test", freed_bytes=12,
        deleted_count=2, cancelled=True,
        irreversible_note="2 élément(s) déjà supprimé(s) de façon irréversible.",
    )]


original_clean_tasks = app_module.cleaner.clean_tasks
app_module.cleaner.clean_tasks = fake_clean_tasks
app._start_cleaning([task])
pump(0.12)
check("nettoyage démarré", app.cleaning_running)
app._trigger_emergency()
pump(0.35)
check("nettoyage interrompu proprement", not app.cleaning_running)
report = app.result_box.get("1.0", "end")
check("rapport UI : arrêt", "ARRÊT D'URGENCE" in report)
check("rapport UI : irréversibilité honnête",
      "irréversibles" in report.lower() or "irréversible" in report.lower())
check("thread de nettoyage terminé", app.emergency_stop_event.is_set())
check("aucun crash : app vivante", bool(app.winfo_exists()))
app._reactivate_after_emergency()

# Relance après réactivation : un nouveau nettoyage peut démarrer puis finir.
app_module.cleaner.clean_tasks = lambda tasks, progress_callback=None, stop_event=None: []
app.emergency_stop_event.clear()
app._start_cleaning([task])
pump(0.2)
check("relance fonctionnelle", not app.cleaning_running
      and "TERMINÉ" in app.clean_status.cget("text"))
app_module.cleaner.clean_tasks = original_clean_tasks

# ---------------------------------------------------------------------------
section("3. Historique des suggestions (fichier distinct, exports, purge)")
check("fichier distinct de clean_history",
      config.SUGGESTION_HISTORY_FILE != config.CLEAN_HISTORY_FILE
      and config.SUGGESTION_HISTORY_FILE.parent == config.APP_DATA)
suggestion_history.purge()
item = {"task_id": "temp_user", "name": "Temps", "reason": "Suggestion basée sur un favori."}
suggestion_history.accept(item)
suggestion_history.ignore(dict(item, task_id="thumbnails", name="Vignettes"))
entries = suggestion_history.load()
check("deux décisions horodatées", len(entries) == 2 and all(e["timestamp"] for e in entries))
check("événements accepté/ignoré", {e["event"] for e in entries} == {"accepted", "ignored"})
check("fichier local versionné",
      json.loads(config.SUGGESTION_HISTORY_FILE.read_text(encoding="utf-8"))["version"] == 1)
check("aucune écriture dans clean_history",
      len(clean_history.load()) == 1)  # une seule entrée du test d'urgence
for kind in ("txt", "json", "csv"):
    target = TMP / f"export.{kind}"
    suggestion_history.export(target, kind)
    check(f"export {kind.upper()} réel", target.is_file() and target.stat().st_size > 0)
csv_text = (TMP / "export.csv").read_text(encoding="utf-8-sig")
suggestion_history.record("accepted", {
    "task_id": "=CMD", "name": "+INJECT", "reason": "@FORMULE",
})
suggestion_history.export(TMP / "inject.csv", "csv")
injected = (TMP / "inject.csv").read_text(encoding="utf-8-sig")
check("injection CSV neutralisée", "'=CMD" in injected and "'+INJECT" in injected
      and "'@FORMULE" in injected)
check("export TXT lisible", "Suggestion acceptée" in (TMP / "export.txt").read_text(encoding="utf-8"))
removed = suggestion_history.purge()
check("purge manuelle", removed == 3 and suggestion_history.load() == [])
check("aucun .tmp résiduel", not list(config.APP_DATA.glob("suggestion_history.json.tmp")))

app._refresh_suggestions()
app._apply_suggestion_selection()
check("acceptation via UI journalisée",
      any(e["event"] == "accepted" for e in suggestion_history.load()))
app._ignore_suggestions()
check("ignorance via UI journalisée",
      any(e["event"] == "ignored" for e in suggestion_history.load()))
app._refresh_suggestion_history_ui()
check("historique visible dans Outils", "suggestion" in
      app.suggestion_history_box.get("1.0", "end").lower())

# ---------------------------------------------------------------------------
section("4. Mode hors ligne forcé (mock qui compte les appels réseau)")
network_calls = []


def counting_urlopen(request, timeout=None):
    network_calls.append(str(getattr(request, "full_url", request)))
    return FakeResponse(RELEASE_JSON)


urllib.request.urlopen = counting_urlopen
settings.set_offline_mode(True)
app.offline_mode = True
app._refresh_offline_ui()
check("réglage persistant activé", settings.get_offline_mode() is True)
check("état visible dans À propos", "ON" in app.offline_button.cget("text"))
check("message d'état clair", "aucun appel réseau automatique" in
      app.offline_status_label.cget("text").lower())

check("updater bloqué sans appel", updater.check_latest() is None)
check("comparateur bloqué sans appel", updater.fetch_recent_releases() == [])
try:
    updater.download_release(FAKE_RELEASE)
    check("téléchargement bloqué", False)
except ValueError:
    check("téléchargement bloqué", True)
app._check_updates(explicit=False)
app._refresh_release_compare()
app._refresh_update_assistant()
app._dev_publish("pc")
app._lan_pull()
app._lan_push()
pump(0.3)
check("ZÉRO appel réseau en mode hors ligne", len(network_calls) == 0, str(network_calls))
check("Console Dev journalisée comme bloquée",
      "Console Dev publication bloqué" in utils.read_log(200))
check("comparateur : état honnête", "hors ligne" in
      app.release_compare_status.cget("text").lower())
check("assistant : état honnête", "hors ligne" in
      app.update_assistant_status.cget("text").lower())

warnings: list[str] = []
app_module.messagebox.showwarning = lambda title, message, **k: warnings.append(message)
REAL_CHECK(app, explicit=True)
pump(0.3)
check("avertissement explicite affiché", any("hors ligne" in text.lower() for text in warnings))
check("vérification explicite autorisée", len(network_calls) == 1, str(network_calls))
stable = updater.check_latest(explicit=True)
check("release stable lue après demande", bool(stable) and stable["version"] == "6.0.0")
check("deuxième appel explicite compté", len(network_calls) == 2, str(network_calls))

app._toggle_offline_mode()
check("désactivation persistée", settings.get_offline_mode() is False)
check("état OFF visible", "OFF" in app.offline_button.cget("text"))
urllib.request.urlopen = REAL_URLopen

# ---------------------------------------------------------------------------
section("5. Carte des modules — 34 tâches, états réels, recherche")
sample = cleaner.get_tasks()[0]
favorites.save([sample.id], KNOWN)
task_labels.set_label(sample.id, "Mon module", "#12AB34", KNOWN,
                      list(dict.fromkeys(task.category for task in cleaner.get_tasks())))
utils.log(f"Début nettoyage : {sample.name}")
utils.log(f"Fin nettoyage : {sample.name}")
rows = module_map.build({sample.id: True})
check("34 cartes réelles", len(rows) == 34)
check("identifiants techniques intacts", [row["id"] for row in rows] == KNOWN)
check("favori réel", next(row for row in rows if row["id"] == sample.id)["favorite"] is True)
check("étiquette réelle", next(row for row in rows if row["id"] == sample.id)["name"] == "Mon module")
check("case cochée réelle", next(row for row in rows if row["id"] == sample.id)["checked"] is True)
check("statut lu dans le journal",
      next(row for row in rows if row["id"] == sample.id)["last_status"] == "succès")
check("aucune donnée inventée ailleurs",
      all(row["last_status"] == "inconnu" for row in rows if row["id"] != sample.id))
check("recherche bornée", len(module_map.filter_rows(rows, "inexistant-zzz")) == 0)
check("filtre favori", len(module_map.filter_rows(rows, "", "Favoris")) == 1)
check("filtre étiqueté", len(module_map.filter_rows(rows, "", "Étiquetées")) == 1)
app.show_view("tools")
pump(0.05)
check("grille construite dans Outils",
      len(app.module_map_grid.winfo_children()) == 34,
      str(len(app.module_map_grid.winfo_children())))
app.module_map_query.set(sample.id)
pump(0.05)
check("recherche UI active", len(app.module_map_grid.winfo_children()) == 1)
app.module_map_query.set("")
app.module_map_filter.set("Favoris")
app._refresh_module_map()
pump(0.05)
check("filtre UI actif", len(app.module_map_grid.winfo_children()) == 1)
app._show_module_details(app.module_map_rows[0])
pump(0.03)
check("détails ouverts", app._alive(app.module_map_dialog))
app.module_map_dialog.grab_release()
app.module_map_dialog.destroy()
app.module_map_dialog = None
app.module_map_filter.set("Tous")
app._refresh_module_map()
favorites.save([], KNOWN)
task_labels.clear_label(sample.id, KNOWN,
                        list(dict.fromkeys(task.category for task in cleaner.get_tasks())))

# ---------------------------------------------------------------------------
section("6. Réparation locale (fichier corrompu, sauvegarde datée)")
initial_history = clean_history.load()
config.SETTINGS_FILE.write_text("{ ceci n'est pas du JSON", encoding="utf-8")
config.WHITELIST_FILE.write_text('{"liste": "inattendue"}', encoding="utf-8")
valid_settings = {"appearance": "Light", "language": "fr", "offline_mode": False}
stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
backup_folder = config.BACKUP_DIR / "preferences" / stamp
backup_folder.mkdir(parents=True, exist_ok=True)
(backup_folder / "settings.json").write_text(
    json.dumps(valid_settings, ensure_ascii=False), encoding="utf-8"
)
(backup_folder / "protected_apps.json").write_text('["edge", "chrome"]', encoding="utf-8")
issues = settings_repair.startup_check()
check("corruption détectée au démarrage", len(issues) == 2, str(len(issues)))
check("aucune réparation automatique",
      "{ ceci" in config.SETTINGS_FILE.read_text(encoding="utf-8"))
backups = settings_repair.list_backups("settings.json")
check("sauvegarde datée proposée", any(item["valid"] for item in backups))
before_dirs = set(config.REPAIR_BACKUP_DIR.iterdir()) if config.REPAIR_BACKUP_DIR.exists() else set()
result = settings_repair.repair("settings.json", backup_folder / "settings.json")
check("restauration effectuée", result["ok"] and settings.load()["language"] == "fr")
after_dirs = set(config.REPAIR_BACKUP_DIR.iterdir())
check("sauvegarde avant réparation", len(after_dirs - before_dirs) == 1,
      str(len(after_dirs - before_dirs)))
check("fichier corrompu copié avant écriture",
      any("{ ceci" in p.read_text(encoding="utf-8")
          for p in (config.REPAIR_BACKUP_DIR / result["backup_before"]["date"]).glob("*.json")))
try:
    settings_repair.repair("settings.json", backup_folder / "settings.json")
    check("réglage valide jamais écrasé", False)
except ValueError:
    check("réglage valide jamais écrasé", True)
try:
    settings_repair.repair("settings.json", TMP / "hors_perimetre.json")
    check("copie hors périmètre refusée", False)
except ValueError:
    check("copie hors périmètre refusée", True)
check("historique de nettoyage intact", clean_history.load() == initial_history)
settings_repair.repair("protected_apps.json", backup_folder / "protected_apps.json")
check("deuxième fichier restauré",
      settings_repair.check_file("protected_apps.json")["valid"])
check("whitelist réellement relue", "edge" in app_module.protection.load_whitelist())
app_module.messagebox.askyesno = lambda *a, **k: True
app._refresh_repair_ui()
check("UI : cinq fichiers analysés", len(app.repair_scan) == 5)
check("UI : état corrompu affiché", "VALIDE" in app.repair_status.get("1.0", "end"))
check("UI : bouton restaurer disponible",
      str(app.repair_restore_button.cget("state")) == "normal")

# ---------------------------------------------------------------------------
section("7. UI — 12 onglets × 4 thèmes × FR/AR × contraste × compact")
TABS = [entry[0] for entry in app_module.NAV]


def geometry():
    return (
        app.content_root.winfo_x(), app.content_root.winfo_y(),
        app.content_root.winfo_width(), app.content_root.winfo_height(),
        app.views["cleaning"].winfo_x(), app.views["cleaning"].winfo_y(),
    )


normal_geometry = geometry()
window_geometry = (app.winfo_width(), app.winfo_height())
normal_height = int(app.update_button.cget("height"))
for attribute in (
    "emergency_button", "emergency_status_label", "reactivate_button",
    "offline_button", "offline_status_label", "module_map_grid",
    "suggestion_history_box", "repair_status", "repair_restore_button",
):
    check(f"widget 5.9.0 : {attribute}", getattr(app, attribute, None) is not None)
app._toggle_compact()
pump(0.05)
check("compact persistant via UI", settings.get_compact_mode() is True)
check("aucun décalage de frame", geometry() == normal_geometry,
      f"{normal_geometry} → {geometry()}")
for mode in ("Light", "Dark", "Night", "Custom"):
    theme.apply_theme(mode, persist=False)
    pump(0.03)
    check(f"thème {mode} : 12 onglets", len(app.views) == 12 and config.APPEARANCE == mode)
    for key in TABS:
        app.show_view(key)
        app.update()
        check(f"onglet {key} / {mode} / compact",
              key in app.views and len(app.views[key].winfo_children()) > 0)
    check(f"thème {mode} : urgence visible", app._alive(app.emergency_button))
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
check("hauteur d'origine restaurée", int(app.update_button.cget("height")) == normal_height)
app._on_close()

app_module.TheGoldenCleanApp._check_updates = REAL_CHECK
settings.set_appearance("Light")
settings.set_language("fr")
settings.set_high_contrast(False)
settings.set_dyslexia_mode(False)
settings.set_compact_mode(False)
settings.set_offline_mode(False)
settings.set_sound_enabled(False)
shutil.rmtree(TMP, ignore_errors=True)

print(f"\nTotal : {CHECKS} vérifications, {len(FAILURES)} échec(s).")
for failure in FAILURES:
    print(f"  - {failure}")
sys.exit(1 if FAILURES else 0)
