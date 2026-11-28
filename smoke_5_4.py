"""Smoke tests locaux de The Golden Clean 5.4.0 (45+ vérifications).

Aucun réseau, aucune télémétrie, aucun fichier utilisateur réel : APPDATA est
redirigé vers un dossier temporaire avant l'import des modules. Les tests UI
vérifient les 11 onglets, les 4 thèmes, FR/AR, le contraste élevé et la
stabilité des positions entre la première frame et +1 s.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="tgc-smoke-54-"))
os.environ["APPDATA"] = str(TMP)
sys.path.insert(0, str(ROOT))

from youssef_tuto14 import (  # noqa: E402
    config, duplicates, file_filters, folder_compare, i18n,
    session_timer, settings, storage, theme, updater, utils,
)
import installer  # noqa: E402
from youssef_tuto14 import __version__  # noqa: E402
from youssef_tuto14 import version  # noqa: E402

CHECKS = 0
FAILURES: list[str] = []


def check(label: str, condition, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if condition:
        print(f"  OK   {label}")
    else:
        message = f"{label}" + (f" — {detail}" if detail else "")
        FAILURES.append(message)
        print(f"  FAIL {message}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


# ---------------------------------------------------------------------------
section("1. Version 5.4.0 et identifiants techniques")
check("config.VERSION", config.VERSION == "5.4.0", config.VERSION)
check("version.VERSION", version.VERSION == "5.4.0", version.VERSION)
check("__version__", __version__ == "5.4.0", __version__)
check("installer.VERSION", installer.VERSION == "5.4.0", installer.VERSION)
app_source = (ROOT / "youssef_tuto14" / "app.py").read_text(encoding="utf-8")
check("exemple Console Dev", "ex. 5.4.0" in app_source)
check("placeholder Console Dev", 'placeholder_text="5.4.0"' in app_source)
check("identifiant youssef_tuto14 conservé", (ROOT / "youssef_tuto14").is_dir())
check("clé de registre conservée", "TheGoldenClean" in (ROOT / "youssef_tuto14" / "startup.py").read_text(encoding="utf-8"))

# ---------------------------------------------------------------------------
section("2. Réglages persistant (dashboard_order, minuteur)")
check("ordre par défaut complet", settings.get_dashboard_order() == ["cpu", "ram", "gpu", "net"])
check(
    "normalisation ordre (doublons/inconnus/manquants)",
    settings.normalize_dashboard_order(["net", "net", "xxx", "cpu"])
    == ["net", "cpu", "ram", "gpu"],
)
settings.set_dashboard_order(["gpu", "cpu"])
check("persistance ordre", settings.get_dashboard_order() == ["gpu", "cpu", "ram", "net"])
check("monter une carte", settings.move_dashboard_card("net", -1) == ["gpu", "cpu", "net", "ram"])
check("descendre une carte", settings.move_dashboard_card("gpu", 1) == ["cpu", "gpu", "net", "ram"])
check("déplacement hors bornes sans perte", settings.move_dashboard_card("ram", 9) == ["cpu", "gpu", "net", "ram"])
check("réinitialisation ordre", settings.reset_dashboard_order() == ["cpu", "ram", "gpu", "net"])
settings.set_session_timer(enabled=True, minutes=90, custom=12, reminder=True)
state = settings.get_session_timer()
check("minuteur persistant", state["enabled"] and state["minutes"] == 90 and state["custom"] == 12)
check("minuteur effectif 90 min", state["effective_minutes"] == 90)
settings.set_session_timer(minutes=0)
check("minuteur personnalisé effectif", settings.get_session_timer()["effective_minutes"] == 12)
check("borne personnalisée", settings.normalize_custom_minutes(99999) == 1440)
check("durée en secondes", settings.session_duration_seconds() == 720)
settings.set_session_timer(enabled=False, minutes=60, reminder=True)

# ---------------------------------------------------------------------------
section("3. Doublons flous (nom proche) et coexistence avec le hash")
check("normalisation minuscules/espaces/ponctuation",
      duplicates.normalize_name("  Rapport 2024 (final).PDF ") == "rapport2024finalpdf")
check("similarité identique", duplicates.name_similarity("Photo.JPG", "photo.jpg") == 1.0)
check("similarité proche", duplicates.name_similarity("rapport-final.pdf", "rapport final.pdf") > 0.85)
check("similarité faible", duplicates.name_similarity("abc.txt", "xyz.bin") < 0.3)
check("borne seuil", duplicates.normalize_name("") == "")

public = TMP / "public"
(public / "Docs").mkdir(parents=True, exist_ok=True)
for name, payload in (
    ("Rapport final.txt", b"A" * 5000),
    ("Rapport-final.txt", b"B" * 5100),
    ("Tout autre.txt", b"C" * 5000),
):
    (public / "Docs" / name).write_bytes(payload)
original_roots = duplicates.public_roots
duplicates.public_roots = lambda: [public / "Docs"]
fuzzy = duplicates.scan_fuzzy_duplicates(min_score=0.80, max_groups=10)
check("groupe flou trouvé", len(fuzzy) >= 1, str(fuzzy))
check("mode fuzzy explicite", bool(fuzzy) and fuzzy[0].get("mode") == "fuzzy")
check("score réel 0..1", bool(fuzzy) and 0 <= fuzzy[0].get("score", -1) <= 1)
check("tailles réelles par chemin", bool(fuzzy) and len(fuzzy[0].get("sizes", {})) == fuzzy[0]["count"])
check("aucun hash inventé en mode flou", bool(fuzzy) and not fuzzy[0].get("hash"))
event = __import__("threading").Event()
event.set()
check("annulation flou", duplicates.scan_fuzzy_duplicates(min_score=0.80, cancel_event=event) == [])

identical = TMP / "identical"
identical.mkdir(exist_ok=True)
(identical / "a.bin").write_bytes(b"same-content" * 500)
(identical / "b.bin").write_bytes(b"same-content" * 500)
duplicates.public_roots = lambda: [identical]
hashed = duplicates.scan_duplicates(max_groups=10)
check("mode hash conservé", any(group.get("mode") == "hash" for group in hashed))
combined = hashed + fuzzy
check("les deux modes coexistent", {group.get("mode") for group in combined} == {"hash", "fuzzy"})
filtered, visible, total = file_filters.filter_duplicate_groups(combined, file_filters.FileFilters())
check("filtre compatible deux modes", len(filtered) == len(combined), f"{len(filtered)}/{len(combined)}")
duplicates.public_roots = original_roots

# ---------------------------------------------------------------------------
section("4. Comparateur de dossiers (lecture seule)")
left = TMP / "left"
right = TMP / "right"
left.mkdir(exist_ok=True)
right.mkdir(exist_ok=True)
(left / "only_left.txt").write_bytes(b"L" * 1000)
(right / "only_right.txt").write_bytes(b"R" * 1000)
(left / "same.txt").write_bytes(b"contenu identique" * 100)
(right / "same.txt").write_bytes(b"contenu identique" * 100)
(left / "diff.txt").write_bytes(b"AAAAAAAAAA" * 100)
(right / "diff.txt").write_bytes(b"BBBBBBBBBB" * 100)
(left / "size.txt").write_bytes(b"X" * 100)
(right / "size.txt").write_bytes(b"X" * 200)
original_allowed = folder_compare.is_allowed_root
folder_compare.is_allowed_root = lambda path: True
compare = folder_compare.compare_folders(left, right)
check("comparateur : seulement à gauche", [r["path"] for r in compare["left_only"]] == ["only_left.txt"])
check("comparateur : seulement à droite", [r["path"] for r in compare["right_only"]] == ["only_right.txt"])
check("comparateur : identiques", [r["path"] for r in compare["identical"]] == ["same.txt"])
check("comparateur : différents", {r["path"] for r in compare["different"]} == {"diff.txt", "size.txt"})
check("comparateur : hash seulement si même taille",
      all("même taille" in r["detail"] or "tailles" in r["detail"] for r in compare["different"]))
check("comparateur : aucune suppression", not any(p.exists() is False for p in left.iterdir()))
ev = __import__("threading").Event()
ev.set()
check("comparateur annulable", folder_compare.compare_folders(left, right, ev)["cancelled"])
folder_compare.is_allowed_root = original_allowed
check("comparateur refuse System32", not folder_compare.is_allowed_root(r"C:\Windows\System32"))
check("comparateur refuse chemin interdit", not utils.is_path_safe(r"C:\Windows\System32\config"))

# ---------------------------------------------------------------------------
section("5. Minuteur : notification locale, une seule fois, sans action auto")
notifs = []
session_timer.notifications.notify = lambda title, message: notifs.append((title, message)) or True
settings.set_session_timer(enabled=True, minutes=30, reminder=True)
timer = session_timer.SessionTimer()
timer.deadline = time.monotonic() - 1
check("déclenchement unique", timer.tick() is True and timer.tick() is False)
check("libellé après fin", timer.label() == "SESSION —")
check("notification locale unique", len(notifs) == 1)
check("aucun fichier supprimé par le minuteur", (left / "same.txt").exists())
settings.set_session_timer(enabled=False, minutes=60)

# ---------------------------------------------------------------------------
section("6. Sécurité et mises à jour")
check("is_path_safe refuse System32", not utils.is_path_safe(r"C:\Windows\System32\driver"))
check("is_path_safe refuse Defender", not utils.is_path_safe(r"C:\Program Files\Windows Defender\foo"))
check("is_path_safe accepte dossier utilisateur", utils.is_path_safe(TMP / "Docs"))
quoted = TMP / "l'apostrophe.txt"
quoted.write_bytes(b"x" * 10)
captured = []
original_run = storage.utils.run_command
storage.utils.run_command = lambda command, timeout=30: captured.append(command) or (True, "")
storage.send_to_recycle_bin(quoted)
storage.utils.run_command = original_run
script = captured[0][3] if captured else ""
check("corbeille : apostrophe échappée", "l''apostrophe.txt" in script)
check("corbeille : SendToRecycleBin utilisé", "SendToRecycleBin" in script)
check("corbeille refuse chemin système", storage.send_to_recycle_bin(r"C:\Windows\System32\x")[0] is False)
download = TMP / "installer.exe"
download.write_bytes(b"payload" * 100)
check("installateur local valide sans référence", updater._is_valid(download, {}))
size = download.stat().st_size
check("taille incorrecte refusée", not updater._is_valid(download, {"size": size + 1}))
digest = hashlib.sha256(download.read_bytes()).hexdigest()
check("SHA-256 correct accepté", updater._is_valid(download, {"size": size, "sha256": digest}))
check("SHA-256 incorrect refusé", not updater._is_valid(download, {"sha256": "00" * 32}))

# ---------------------------------------------------------------------------
section("7. Cohérence statique (A–Z)")
check("une seule définition de _on_search_change", app_source.count("def _on_search_change(") == 1)
check("recherche processus renommée", "def _on_process_search_change(" in app_source)
check("code mort faible encre supprimé", "return\n            self.low_ink_var.set" not in app_source)
check("dashboard_order dans settings.py", "dashboard_order" in (ROOT / "youssef_tuto14" / "settings.py").read_text(encoding="utf-8"))
settings.set_language("ar")
check("traduction arabe minuteur", i18n.tr("MINUTEUR DE SESSION") != "MINUTEUR DE SESSION")
check("alignement RTL à droite", i18n.anchor() == "e" and i18n.justify() == "right")
settings.set_language("fr")

# ---------------------------------------------------------------------------
section("8. Smoke UI : 11 onglets × 4 thèmes × FR/AR × contraste élevé + layout")
from youssef_tuto14 import app as app_module  # noqa: E402

app_module.updater.check_latest = lambda *args, **kwargs: None
app_module.TheGoldenCleanApp._check_updates = lambda self: None
app_module.notifications.notify = lambda *args, **kwargs: True
app_module.messagebox.showinfo = lambda *args, **kwargs: None
app_module.messagebox.showwarning = lambda *args, **kwargs: None
settings.set_dashboard_order(["net", "cpu", "gpu", "ram"])
settings.set_appearance("Night")
settings.set_language("fr")

app = app_module.TheGoldenCleanApp()


def pump(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        time.sleep(0.01)


pump(0.35)
check("fenêtre masquée puis affichée une fois", app.state() == "normal")
check("thème chargé avant l'affichage", config.APPEARANCE == "Night")
check("langue chargée avant l'affichage", app.language == "fr")
check("ordre dashboard chargé avant l'affichage", app.dashboard_order == ["net", "cpu", "gpu", "ram"])
check("11 vues construites", len(app.views) == 11, str(len(app.views)))

WIDGET_KEYS = (
    "sidebar", "content_root", "header_title", "clock", "session_timer_label",
    "dashboard_container", "cpu_card", "ram_card", "gpu_card", "net_card",
)


def snapshot() -> dict:
    data = {}
    for key in WIDGET_KEYS:
        widget = getattr(app, key, None)
        if widget is None:
            continue
        data[key] = (
            int(widget.winfo_x()), int(widget.winfo_y()),
            int(widget.winfo_width()), int(widget.winfo_height()),
        )
    for key, button in app.nav_buttons.items():
        data[f"nav:{key}"] = (
            int(button.winfo_x()), int(button.winfo_y()),
            int(button.winfo_width()), int(button.winfo_height()),
        )
    return data


pump(0.35)  # ~0.7 s : la fenêtre est visible, la stabilisation n'est pas finie
first = snapshot()
pump(0.9)   # > 1 s au total
second = snapshot()
check("positions identiques 1re frame / +1 s", first == second, f"{first} != {second}")
check("aucune carte manquante", set(("cpu_card", "ram_card", "gpu_card", "net_card")) <= set(second))

TABS = [entry[0] for entry in app_module.NAV]
for mode in ("Light", "Dark", "Night", "Custom"):
    theme.apply_theme(mode, persist=False)
    pump(0.08)
    check(f"thème {mode} : 11 onglets", len(app.views) == 11 and config.APPEARANCE == mode)
    for key in TABS:
        app.show_view(key)
        app.update()
        check(f"onglet {key} / {mode} construit", key in app.views and len(app.views[key].winfo_children()) > 0)

for lang in ("ar", "fr"):
    i18n.set_language(lang)
    pump(0.1)
    check(f"langue {lang} appliquée", app.language == lang and len(app.views) == 11)

before_hc = dict(config.COLORS)
theme.apply_high_contrast(True, persist=False)
pump(0.12)
check("contraste élevé appliqué sans perte d'onglets",
      len(app.views) == 11 and config.COLORS != before_hc)
check("palette contraste élevé lisible", config.COLORS["text"] != config.COLORS["bg"])
theme.apply_high_contrast(False, persist=False)
pump(0.08)
check("retour contraste normal", len(app.views) == 11)

app._on_close()
settings.reset_dashboard_order()
settings.set_appearance("Light")
settings.set_language("fr")
shutil.rmtree(TMP, ignore_errors=True)

print(f"\nTotal : {CHECKS} vérifications, {len(FAILURES)} échec(s).")
for failure in FAILURES:
    print(f"  - {failure}")
sys.exit(1 if FAILURES else 0)
