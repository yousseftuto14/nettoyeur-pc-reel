"""Widgets bureau professionnels : deux interfaces, tailles, verrou, invisible, contrôle."""

from __future__ import annotations

import ctypes
import json
import uuid
from pathlib import Path

import customtkinter as ctk

from . import config, utils
from .config import COLORS
from .modernui import GradientStrip, MiniChart, tint
from .utils import log

# Rôles de la palette Or : or, champagne, ivoire et vert sauge uniquement.
METRIC_ROLES = {
    "cpu": "accent",
    "ram": "green",
    "gpu": "purple",
    "net": "pink",
    "disk": "orange",
}

METRICS: dict[str, dict] = {
    "cpu": {"label": "PROCESSEUR", "color": COLORS["accent"], "unit": "%"},
    "ram": {"label": "MÉMOIRE", "color": COLORS["green"], "unit": "%"},
    "gpu": {"label": "GPU", "color": COLORS["purple"], "unit": "%"},
    "net": {"label": "RÉSEAU", "color": COLORS["pink"], "unit": ""},
    "disk": {"label": "STOCKAGE", "color": COLORS["orange"], "unit": "%"},
}

PERFORMANCE_MODE = False  # rafraîchissement allégé, sans couper le monitoring
LOW_INK = False  # rendu plat (faible encre), sans couper le monitoring
HIGH_CONTRAST = False  # contraste renforcé, sans couper le monitoring
WIDGET_REFRESH_MS = 700


def set_performance_mode(enabled: bool) -> None:
    """Ralentit les widgets bureau en mode performance (réversible)."""
    global PERFORMANCE_MODE
    PERFORMANCE_MODE = bool(enabled)


def set_low_ink(enabled: bool) -> None:
    """Active le rendu plat des widgets (opacité pleine, pas de dégradé)."""
    global LOW_INK
    LOW_INK = bool(enabled)


def set_high_contrast(enabled: bool) -> None:
    """Active le contraste renforcé des widgets (opacité pleine, pas de halo)."""
    global HIGH_CONTRAST
    HIGH_CONTRAST = bool(enabled)


def widget_refresh_ms() -> int:
    return config.PERF_WIDGET_MS if PERFORMANCE_MODE else WIDGET_REFRESH_MS


def refresh_metrics() -> None:
    """Réaligne les couleurs des métriques sur la palette active (API inchangée)."""
    for key, role in METRIC_ROLES.items():
        METRICS[key]["color"] = COLORS[role]

SIZES = {
    "Petit": {"width": 165, "height_factor": 40},
    "Moyen": {"width": 215, "height_factor": 48},
    "Grand": {"width": 290, "height_factor": 62},
}

DEFAULTS = {
    "style": "compact",
    "locked": False,
    "hidden": False,
    "fullscreen": False,
    "opacity": 0.92,
    "width": 215,
    "size": "Moyen",
    "x": 60,
    "y": 100,
}


def _load() -> list[dict]:
    try:
        if config.WIDGETS_FILE.exists():
            data = json.loads(config.WIDGETS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
    except Exception as exc:
        utils.log(f"Lecture widgets : {exc}", "WARNING")
    return []


def _save(widgets: list[dict]) -> None:
    try:
        config.ensure_app_dirs()
        config.WIDGETS_FILE.write_text(
            json.dumps(widgets, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except Exception as exc:
        utils.log(f"Écriture widgets : {exc}", "WARNING")


def set_click_through(window, enabled: bool) -> None:
    """Rend la fenêtre transparente aux clics (utile en plein écran)."""
    try:
        import ctypes

        hwnd = int(window.winfo_id())
        user32 = ctypes.windll.user32
        get_ptr = user32.GetWindowLongPtrW
        get_ptr.restype = ctypes.c_ssize_t
        get_ptr.argtypes = [ctypes.c_void_p, ctypes.c_int]
        set_ptr = user32.SetWindowLongPtrW
        set_ptr.restype = ctypes.c_ssize_t
        set_ptr.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        style = get_ptr(ctypes.c_void_p(hwnd), -20)
        if enabled:
            style |= 0x20 | 0x80000  # WS_EX_TRANSPARENT | WS_EX_LAYERED
        else:
            style &= ~0x20
        set_ptr(ctypes.c_void_p(hwnd), -20, ctypes.c_ssize_t(style))
    except Exception as exc:
        utils.log(f"Click-through : {exc}", "WARNING")


class WidgetControl(ctk.CTkToplevel):
    """Petite barre flottante pour piloter un widget verrouillé/invisible/plein écran."""

    def __init__(self, widget: "DesktopWidget") -> None:
        super().__init__(widget.master)
        self.widget_ref = widget
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 1.0 if (LOW_INK or HIGH_CONTRAST) else 0.95)
        self.configure(fg_color=COLORS["panel"])
        self.geometry(f"116x164+{max(6, widget.winfo_x() - 122)}+{max(6, widget.winfo_y())}")

        frame = ctk.CTkFrame(
            self, fg_color=COLORS["panel"], corner_radius=2 if LOW_INK else 10,
            border_width=0 if LOW_INK else 1,
            border_color=COLORS["accent"] if LOW_INK else tint(COLORS["accent"], 0.55),
        )
        frame.pack(fill="both", expand=True, padx=2, pady=2)
        if not LOW_INK:
            GradientStrip(frame, COLORS["accent"], height=3).pack(
                fill="x", padx=8, pady=(6, 0)
            )
        ctk.CTkLabel(frame, text="TGC", font=("Cascadia Mono", 9, "bold"),
                     text_color=COLORS["accent"]).pack(pady=(6, 2))
        for text, command, color in (
            ("AFFICHER", widget.toggle_hidden, COLORS["green"]),
            ("DÉVERROUILLER", widget.toggle_lock, COLORS["accent"]),
            ("RESTAURER", widget.restore_size, COLORS["orange"]),
            ("FERMER", widget.close, COLORS["danger"]),
        ):
            ctk.CTkButton(
                frame, text=text, height=24, font=("Segoe UI", 9),
                fg_color=COLORS["panel"] if LOW_INK else tint(color, 0.16),
                text_color=color, command=command,
            ).pack(fill="x", padx=6, pady=2)

    def place_near(self) -> None:
        self.geometry(f"116x164+{max(6, self.widget_ref.winfo_x() - 122)}+{max(6, self.widget_ref.winfo_y())}")


class DesktopWidget(ctk.CTkToplevel):
    """Widget flottant alimenté par le moniteur, redimensionnable et configurable."""

    def __init__(self, master, settings: dict, monitor, manager) -> None:
        super().__init__(master)
        self.settings = {**DEFAULTS, **settings}
        self.monitor = monitor
        self.manager = manager
        self.metrics: list[str] = [
            key for key in self.settings.get("metrics", ["cpu", "ram"]) if key in METRICS
        ]
        if not self.metrics:
            self.metrics = ["cpu", "ram"]

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self._apply_opacity()
        self.configure(fg_color=COLORS["bg"])
        self._control: WidgetControl | None = None
        self._drag: tuple[int, int] = (0, 0)
        self._resizing = False
        self._menu: ctk.CTkToplevel | None = None

        self._apply_geometry()
        self._build()
        self._sync_state()
        self._update()
        self._after_id = self.after(widget_refresh_ms(), self._loop)

        self.bind("<ButtonPress-3>", lambda event: self._open_menu())
        self.bind("<ButtonPress-1>", self._drag_start)
        self.bind("<B1-Motion>", self._drag_move)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build(self) -> None:
        for child in list(self.winfo_children()):
            child.destroy()
        self.bars: dict[str, ctk.CTkProgressBar] = {}
        self.values: dict[str, ctk.CTkLabel] = {}
        self.charts: dict[str, MiniChart] = {}

        self.frame = ctk.CTkFrame(
            self, fg_color=COLORS["panel"], corner_radius=2 if LOW_INK else 14,
            border_width=0 if LOW_INK else 1, border_color=COLORS["border"],
        )
        self.frame.pack(fill="both", expand=True, padx=2, pady=2)

        header = ctk.CTkFrame(self.frame, fg_color="transparent")
        header.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(
            header, text="TGC  ·  LIVE", font=("Cascadia Mono", 10, "bold"),
            text_color=COLORS["accent"], anchor="w",
        ).pack(side="left")
        opacity_percent = int(float(self.settings.get("opacity", 0.92)) * 100)
        ctk.CTkLabel(
            header,
            text=f"{self.settings.get('style', 'compact').upper()}  ·  {opacity_percent}%",
            font=("Segoe UI", 8), text_color=COLORS["text_muted"],
        ).pack(side="right")

        dashboard = self.settings.get("style") == "dashboard"
        for key in self.metrics:
            spec = METRICS[key]
            row = ctk.CTkFrame(self.frame, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=(6 if dashboard else 3, 4))
            top = ctk.CTkFrame(row, fg_color="transparent")
            top.pack(fill="x")
            ctk.CTkLabel(
                top, text=spec["label"], font=("Segoe UI", 9 if not dashboard else 10),
                text_color=COLORS["text_muted"], anchor="w",
            ).pack(side="left")
            value = ctk.CTkLabel(
                top, text="—",
                font=("Cascadia Mono", 14 if dashboard else 11, "bold"),
                text_color=spec["color"], anchor="e",
            )
            value.pack(side="right")
            self.values[key] = value
            if dashboard and not LOW_INK:
                chart = MiniChart(row, color=spec["color"], height=46, max_value=100)
                chart.pack(fill="x", pady=(4, 0))
                self.charts[key] = chart
            else:
                # Faible encre : une barre plate remplace la courbe remplie.
                bar = ctk.CTkProgressBar(
                    row, height=5 if LOW_INK else (7 if not dashboard else 10),
                    progress_color=spec["color"], fg_color=COLORS["border"],
                )
                bar.set(0)
                bar.pack(fill="x", pady=(3, 2))
                self.bars[key] = bar

        grip = ctk.CTkLabel(
            self.frame, text="◢", font=("Segoe UI", 13, "bold"),
            text_color=COLORS["accent"],
        )
        grip.pack(side="bottom", anchor="e", padx=(0, 6), pady=(0, 4))
        grip.bind("<ButtonPress-1>", self._resize_start)
        grip.bind("<B1-Motion>", self._resize_move)
        self._grip = grip

    # ------------------------------------------------------------------
    # Géométrie / état
    # ------------------------------------------------------------------
    def _apply_geometry(self) -> None:
        if self.settings.get("fullscreen"):
            width = self.winfo_screenwidth()
            height = self.winfo_screenheight()
            self.geometry(f"{width}x{height}+0+0")
        else:
            width = int(self.settings.get("width", 215))
            preset = SIZES.get(self.settings.get("size", "Moyen"), SIZES["Moyen"])
            per_metric = preset["height_factor"]
            if self.settings.get("style") == "dashboard":
                per_metric += 34
            height = 52 + per_metric * max(1, len(self.metrics))
            x = int(self.settings.get("x", 60))
            y = int(self.settings.get("y", 100))
            self.geometry(f"{width}x{height}+{x}+{y}")

    def _apply_opacity(self) -> None:
        value = float(self.settings.get("opacity", 0.92))
        if LOW_INK or HIGH_CONTRAST:
            # Faible encre / contraste renforcé = aucune transparence, même si
            # un widget a été réglé opaque à 40 % auparavant (réglage conservé).
            self.attributes("-alpha", 1.0)
        else:
            self.attributes("-alpha", max(0.12, min(1.0, value)))

    def _sync_state(self) -> None:
        if self.settings.get("hidden"):
            self.withdraw()
        else:
            self.deiconify()
        set_click_through(self, bool(self.settings.get("fullscreen")))
        needs_control = (
            self.settings.get("hidden")
            or self.settings.get("locked")
            or self.settings.get("fullscreen")
        )
        if needs_control and self._control is None:
            self._control = WidgetControl(self)
        elif not needs_control and self._control is not None:
            try:
                self._control.destroy()
            except Exception:
                pass
            self._control = None
        if self._control:
            self._control.place_near()

    def _persist(self) -> None:
        self.manager.update_settings(self.settings)

    # ------------------------------------------------------------------
    # Interactions
    # ------------------------------------------------------------------
    def _drag_start(self, event) -> None:
        if self.settings.get("locked") or self.settings.get("fullscreen"):
            return
        self._drag = (event.x, event.y)

    def _drag_move(self, event) -> None:
        if self.settings.get("locked") or self.settings.get("fullscreen"):
            return
        x = self.winfo_x() + event.x - self._drag[0]
        y = self.winfo_y() + event.y - self._drag[1]
        max_x = max(0, self.winfo_screenwidth() - self.winfo_width())
        max_y = max(0, self.winfo_screenheight() - self.winfo_height())
        x, y = max(0, min(x, max_x)), max(0, min(y, max_y))
        self.geometry(f"+{x}+{y}")
        self.settings["x"], self.settings["y"] = x, y
        if self._control:
            self._control.place_near()
        self._persist()

    def _resize_start(self, event) -> None:
        if self.settings.get("locked") or self.settings.get("fullscreen"):
            return
        self._resizing = True
        self._resize_origin = (event.x_root, event.y_root, self.winfo_width(), self.winfo_height())

    def _resize_move(self, event) -> None:
        if not self._resizing:
            return
        start_x, start_y, start_w, start_h = self._resize_origin
        width = max(150, min(self.winfo_screenwidth(), start_w + event.x_root - start_x))
        height = max(110, min(self.winfo_screenheight(), start_h + event.y_root - start_y))
        self.geometry(f"{int(width)}x{int(height)}+{self.winfo_x()}+{self.winfo_y()}")
        self.settings["width"] = int(width)
        self._persist()

    # ------------------------------------------------------------------
    # Actions publiques
    # ------------------------------------------------------------------
    def toggle_lock(self) -> None:
        self.settings["locked"] = not self.settings.get("locked", False)
        self._sync_state()
        self._persist()
        self._close_menu()

    def toggle_hidden(self) -> None:
        self.settings["hidden"] = not self.settings.get("hidden", False)
        self._sync_state()
        self._persist()
        self._close_menu()

    def restore_size(self) -> None:
        self.settings["fullscreen"] = False
        self.settings["hidden"] = False
        self._apply_geometry()
        self._sync_state()
        self._persist()
        self._close_menu()

    def set_style(self, style: str) -> None:
        self.settings["style"] = style
        self._build()
        self._apply_geometry()
        self._sync_state()
        self._persist()
        self._close_menu()

    def set_size(self, name: str) -> None:
        if name == "Plein écran":
            self.settings["fullscreen"] = True
            self.settings["hidden"] = False
        else:
            self.settings["fullscreen"] = False
            self.settings["size"] = name
            self.settings["width"] = SIZES.get(name, SIZES["Moyen"])["width"]
            self.settings["hidden"] = False
        self._apply_geometry()
        self._sync_state()
        self._persist()
        self._close_menu()

    def set_opacity_cycle(self) -> None:
        values = [1.0, 0.92, 0.7, 0.4, 0.18]
        current = float(self.settings.get("opacity", 0.92))
        next_value = values[(values.index(min(values, key=lambda v: abs(v - current))) + 1) % len(values)]
        self.settings["opacity"] = next_value
        self._apply_opacity()
        self._persist()
        self._close_menu()

    def refresh_theme(self) -> None:
        """Reconstruit le widget avec la palette active et le mode faible encre."""
        refresh_metrics()
        self._close_menu()
        if self._control is not None:
            try:
                self._control.destroy()
            except Exception:
                pass
            self._control = None
        self._build()
        self._apply_geometry()
        self._sync_state()
        self._update()

    def close(self) -> None:
        self.manager.remove(self.settings.get("id"), save=True)
        if self._control:
            try:
                self._control.destroy()
            except Exception:
                pass
        self._close_menu()
        try:
            self.after_cancel(self._after_id)
        except Exception:
            pass
        self.destroy()

    # ------------------------------------------------------------------
    # Menu contextuel
    # ------------------------------------------------------------------
    def _close_menu(self) -> None:
        if self._menu is not None:
            try:
                self._menu.destroy()
            except Exception:
                pass
            self._menu = None

    def _open_menu(self) -> None:
        self._close_menu()
        menu = ctk.CTkToplevel(self)
        menu.overrideredirect(True)
        menu.attributes("-topmost", True)
        menu.configure(fg_color=COLORS["panel"])
        menu.geometry(f"190x352+{self.winfo_x() + 20}+{self.winfo_y() + 20}")
        frame = ctk.CTkFrame(
            menu, fg_color=COLORS["panel"], corner_radius=2 if LOW_INK else 12,
            border_width=0 if LOW_INK else 1, border_color=COLORS["border"],
        )
        frame.pack(fill="both", expand=True, padx=2, pady=2)
        if not LOW_INK:
            GradientStrip(frame, COLORS["accent"], height=3).pack(
                fill="x", padx=8, pady=(6, 0)
            )
        ctk.CTkLabel(
            frame, text="WIDGET TGC  ·  OR", font=("Cascadia Mono", 10, "bold"),
            text_color=COLORS["accent"],
        ).pack(pady=(8, 6))
        buttons = [
            ("Verrouiller / Déverrouiller", self.toggle_lock, COLORS["accent"]),
            ("Masquer / Afficher", self.toggle_hidden, COLORS["green"]),
            ("Interface COMPACT", lambda: self.set_style("compact"), COLORS["info"]),
            ("Interface DASHBOARD", lambda: self.set_style("dashboard"), COLORS["purple"]),
            ("Taille Petit", lambda: self.set_size("Petit"), COLORS["orange"]),
            ("Taille Moyen", lambda: self.set_size("Moyen"), COLORS["orange"]),
            ("Taille Grand", lambda: self.set_size("Grand"), COLORS["orange"]),
            ("Plein écran", lambda: self.set_size("Plein écran"), COLORS["pink"]),
            ("Changer opacité", self.set_opacity_cycle, COLORS["text"]),
            ("Fermer le widget", self.close, COLORS["danger"]),
        ]
        for text, command, color in buttons:
            ctk.CTkButton(
                frame, text=text, height=25, font=("Segoe UI", 10),
                fg_color=COLORS["panel"] if LOW_INK else tint(color, 0.14),
                text_color=color, command=command,
            ).pack(fill="x", padx=8, pady=2)
        self._menu = menu

    # ------------------------------------------------------------------
    # Boucle de données
    # ------------------------------------------------------------------
    def _loop(self) -> None:
        self._update()
        self._after_id = self.after(widget_refresh_ms(), self._loop)

    def _update(self) -> None:
        try:
            data = self.monitor.snapshot()
            for key in self.metrics:
                if key == "cpu":
                    value, text = data["cpu"], f"{data['cpu']:.0f} %"
                elif key == "ram":
                    value, text = data["ram"], f"{data['ram']:.0f} %"
                elif key == "gpu":
                    usage = data.get("gpu_usage")
                    value = usage if usage is not None else 0.0
                    text = f"{usage:.0f} %" if usage is not None else "—"
                elif key == "net":
                    down = data.get("net_down", 0.0) / 1_000_000
                    up = data.get("net_up", 0.0) / 1_000_000
                    value = min(100.0, max(down, up) * 20)
                    text = f"↓{down:.1f} ↑{up:.1f} M"
                else:
                    value, text = data["disk"], f"{data['disk']:.0f} %"
                label = self.values.get(key)
                if label:
                    label.configure(text=text)
                bar = self.bars.get(key)
                if bar:
                    bar.set(max(0.0, min(1.0, value / 100.0)))
                chart = self.charts.get(key)
                if chart:
                    chart.push(value)
        except Exception as exc:
            utils.log(f"Widget update : {exc}", "WARNING")


class WidgetManager:
    def __init__(self, master, monitor) -> None:
        self.master = master
        self.monitor = monitor
        self.widgets: dict[str, DesktopWidget] = {}
        self.settings: list[dict] = _load()

    def save(self) -> None:
        _save(self.settings)

    def update_settings(self, settings: dict) -> None:
        for index, item in enumerate(self.settings):
            if item.get("id") == settings.get("id"):
                self.settings[index] = settings
                break
        self.save()

    def create(self, settings: dict) -> DesktopWidget:
        settings = dict(settings)
        settings.setdefault("id", uuid.uuid4().hex[:8])
        settings.setdefault("x", 60 + len(self.widgets) * 30)
        settings.setdefault("y", 100 + len(self.widgets) * 30)
        merged = {**DEFAULTS, **settings}
        self.settings.append(merged)
        widget = DesktopWidget(self.master, merged, self.monitor, self)
        self.widgets[merged["id"]] = widget
        self.save()
        utils.log(f"Widget créé : {merged.get('metrics')} / {merged.get('style')}")
        return widget

    def remove(self, widget_id: str | None, save: bool = False) -> None:
        if widget_id:
            self.widgets.pop(widget_id, None)
            self.settings = [item for item in self.settings if item.get("id") != widget_id]
        if save:
            self.save()

    def remove_all(self) -> None:
        for widget in list(self.widgets.values()):
            try:
                widget.destroy()
            except Exception:
                pass
        self.widgets.clear()
        self.settings.clear()
        self.save()

    def restore_all(self) -> None:
        refresh_metrics()
        for settings in list(self.settings):
            merged = {**DEFAULTS, **settings}
            widget = DesktopWidget(self.master, merged, self.monitor, self)
            self.widgets[merged["id"]] = widget
        utils.log(f"Widgets restaurés : {len(self.widgets)}")

    def retheme_all(self) -> None:
        """Réapplique la palette courante à tous les widgets du bureau."""
        refresh_metrics()
        for widget in list(self.widgets.values()):
            try:
                widget.refresh_theme()
            except Exception as exc:
                log(f"Thème widget : {exc}", "WARNING")
