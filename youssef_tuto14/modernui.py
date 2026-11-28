"""Widgets dessinés sur mesure — rendu néon premium, sans widget natif daté."""

from __future__ import annotations

import math
from collections import deque

import customtkinter as ctk
import tkinter as tk

from . import clean_history, config, theme
from .config import COLORS
from .i18n import (
    anchor as rtl_anchor, attach_tooltip, justify as rtl_justify, tr as rtl_tr,
)
from .utils import format_size

# Polices des canvas : recalculées via theme.scaled_font() à chaque bascule
# d'échelle (1.0 / 1.15 / 1.30), avant la reconstruction des vues.
_FONT_BASE = {
    "FONT_MONO": ("Cascadia Mono", 10),
    "FONT_MONO_BIG": ("Cascadia Mono", 21, "bold"),
    "FONT_UI": ("Segoe UI", 12),
    "FONT_UI_BOLD": ("Segoe UI", 13, "bold"),
    "FONT_TINY": ("Segoe UI", 10),
}


def refresh_fonts() -> None:
    """Applique le facteur de police persistant aux polices dessinées."""
    globals().update(
        {name: theme.scaled_font(base) for name, base in _FONT_BASE.items()}
    )


refresh_fonts()

# ---------------------------------------------------------------------------
# Gestion centralisée des redessins.
# Pendant un redimensionnement, on suspend TOUS les canvas : Windows gère le
# déplacement des pixels (GPU/DWM) et l'interface ne sature pas le processeur.
# ---------------------------------------------------------------------------
PAINT_PAUSED = False
PERFORMANCE_MODE = False  # rendu allégé ; n'affecte ni le nettoyage ni le monitoring
LOW_INK = False  # rendu plat ; compatible avec les 3 palettes et le mode performance
HIGH_CONTRAST = False  # contraste renforcé : traits francs, pas de halo
_pending_paints: dict[int, str] = {}


def set_performance_mode(enabled: bool) -> None:
    """Active/désactive le rendu allégé (immédiat, sans reconstruire l'UI)."""
    global PERFORMANCE_MODE
    PERFORMANCE_MODE = bool(enabled)


def set_low_ink(enabled: bool) -> None:
    """Active/désactive le rendu plat (faible encre), sans toucher au rendu réel."""
    global LOW_INK
    LOW_INK = bool(enabled)


def low_ink() -> bool:
    """État du rendu faible encre (utilisé par les canvas)."""
    return LOW_INK


def set_high_contrast(enabled: bool) -> None:
    """Active le contraste renforcé des canvas sans toucher au nettoyage."""
    global HIGH_CONTRAST
    HIGH_CONTRAST = bool(enabled)


def high_contrast() -> bool:
    """État du contraste renforcé (utilisé par les canvas)."""
    return HIGH_CONTRAST


def paint_delay(delay: int) -> int:
    """Debounce des canvas, allongé en mode performance."""
    return int(delay * config.PERF_PAINT_SCALE) if PERFORMANCE_MODE else delay


def chart_points() -> int:
    """Nombre de points par courbe, réduit en mode performance."""
    return config.PERF_CHART_POINTS if PERFORMANCE_MODE else config.HISTORY_LENGTH


def schedule_paint(widget, method, delay: int = 90) -> None:
    """Regroupe les demandes de redessin et ignore celles pendant un resize."""
    delay = paint_delay(delay)
    key = id(widget)
    previous = _pending_paints.pop(key, None)
    if previous:
        try:
            widget.after_cancel(previous)
        except Exception:
            pass

    def run() -> None:
        _pending_paints.pop(key, None)
        # Une reconstruction de thème peut détruire le widget entre la
        # planification et l'exécution : ne jamais dessiner sur un canvas mort.
        if PAINT_PAUSED or not widget.winfo_exists():
            return
        try:
            method()
        except Exception:
            pass

    try:
        _pending_paints[key] = widget.after(delay, run)
    except Exception:
        pass


def shade(hex_color: str, factor: float) -> str:
    value = hex_color.lstrip("#")
    try:
        channels = [int(value[i : i + 2], 16) for i in (0, 2, 4)]
    except ValueError:
        return COLORS["panel_light"]
    if LOW_INK or HIGH_CONTRAST:
        # Aucun dégradé : une couleur plate pour les traits, une surface unie
        # pour les fonds/halos. Le texte garde sa couleur d'origine.
        return COLORS["border"] if factor >= 1 else COLORS["panel_light"]
    return "#" + "".join(
        f"{max(0, min(255, int(channel * factor))):02x}" for channel in channels
    )


def tint(hex_color: str, strength: float) -> str:
    """Mélange une couleur avec le blanc (fond clair The Golden Clean)."""
    value = hex_color.lstrip("#")
    try:
        channels = [int(value[i : i + 2], 16) for i in (0, 2, 4)]
    except ValueError:
        return COLORS["panel_light"]
    if LOW_INK or HIGH_CONTRAST:
        # Faible encre / contraste : pas de mélange progressif, donc pas de
        # halo ni d'ombrage. Les valeurs faibles servent de fond, les fortes
        # de texte (ou de la couleur sémantique en contraste renforcé).
        return COLORS["border"] if strength < 0.5 else hex_color
    amount = max(0.0, min(1.0, strength))
    return "#" + "".join(
        f"{int(255 * (1 - amount) + channel * amount):02x}" for channel in channels
    )


def round_rect(
    canvas: tk.Canvas,
    x1: float, y1: float, x2: float, y2: float,
    radius: float = 10,
    fill: str | None = None,
    outline: str | None = None,
    width: int = 1,
) -> None:
    """Rectangle arrondi dessiné à la main (le Canvas natif n'en a pas)."""
    if LOW_INK:
        radius = min(radius, 2.0)  # coins plats, pas d'effet néon
    points: list[tuple[float, float]] = []
    corners = (
        (x2 - radius, y1 + radius, -90),
        (x2 - radius, y2 - radius, 0),
        (x1 + radius, y2 - radius, 90),
        (x1 + radius, y1 + radius, 180),
    )
    steps = 2 if PERFORMANCE_MODE else 4
    for cx, cy, start in corners:
        for step in range(steps):
            angle = math.radians(start + step * (60 if steps == 2 else 30))
            points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    if fill:
        canvas.create_polygon(points, fill=fill, outline="", smooth=True)
    if outline:
        canvas.create_line(points + [points[0]], fill=outline, width=width, smooth=True)


class GradientStrip(ctk.CTkFrame):
    """Fine barre de dégradé en tête de carte."""

    def __init__(self, master, color: str, height: int = 3) -> None:
        super().__init__(master, fg_color=COLORS["panel"], height=height)
        self.canvas = tk.Canvas(
            self, height=height, bg=COLORS["panel"], highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="x")
        self.color = color
        self.bind("<Configure>", lambda _event=None: schedule_paint(self, self._paint, 120))

    def _paint(self) -> None:
        self.canvas.delete("all")
        width = max(10, self.canvas.winfo_width())
        # Gradient désactivé en performance ou faible encre : bande unie.
        if PERFORMANCE_MODE or LOW_INK or HIGH_CONTRAST:
            self.canvas.create_rectangle(
                0, 0, width, 2 if LOW_INK else 4,
                fill=self.color if LOW_INK else tint(self.color, 0.75), outline="",
            )
            return
        steps = 40
        for index in range(steps):
            x = index * width / steps
            factor = 0.25 + 0.75 * (index / steps)
            self.canvas.create_rectangle(
                x, 0, x + width / steps + 1, 4,
                fill=tint(self.color, factor), outline="",
            )


class NeonGauge(ctk.CTkFrame):
    """Jauge circulaire 270° avec interpolation animée."""

    def __init__(
        self, master, color: str, size: int = 132, suffix: str = "%"
    ) -> None:
        super().__init__(master, fg_color=COLORS["panel"])
        self.color = color
        self.size = size
        self.suffix = suffix
        self.target = 0.0
        self.current = 0.0
        self.available = True
        self.canvas = tk.Canvas(
            self, width=size, height=size, bg=COLORS["panel"],
            highlightthickness=0, bd=0,
        )
        self.canvas.pack()
        self._paint()

    def set_target(self, value: float | None, available: bool = True) -> None:
        self.available = available
        self.target = 0.0 if value is None else max(0.0, min(100.0, float(value)))

    def tick(self) -> None:
        delta = self.target - self.current
        if abs(delta) < 0.15:
            self.current = self.target
        else:
            self.current += delta * 0.18
        self._paint()

    def _paint(self) -> None:
        if PAINT_PAUSED:
            return
        canvas = self.canvas
        canvas.delete("all")
        size = self.size
        box = (8, 8, size - 8, size - 8)
        # Halo néon supprimé en performance ou faible encre (dessin coûteux).
        if not PERFORMANCE_MODE and not LOW_INK and not HIGH_CONTRAST:
            for width, factor in ((16, 0.10), (12, 0.16)):
                canvas.create_arc(
                    *box, start=135, extent=-(self.current / 100) * 270,
                    style="arc", width=width, outline=tint(self.color, factor),
                )
        track_width = 4 if LOW_INK else 8
        canvas.create_arc(
            *box, start=135, extent=-270, style="arc", width=track_width,
            outline=tint(self.color, 0.16),
        )
        canvas.create_arc(
            *box, start=135, extent=-(self.current / 100) * 270,
            style="arc", width=track_width, outline=self.color,
        )
        text = "—" if not self.available else f"{self.current:.0f}{self.suffix}"
        canvas.create_text(
            size / 2, size / 2 - 4, text=text,
            font=FONT_MONO_BIG, fill=COLORS["text"] if self.available else COLORS["text_muted"],
        )


class MiniChart(ctk.CTkFrame):
    """Courbe remplie avec point lumineux en fin de série."""

    def __init__(
        self, master, color: str, height: int = 54, max_value: float = 100.0,
        bg: str | None = None,
    ) -> None:
        background = bg or COLORS["panel"]
        super().__init__(master, fg_color=background, corner_radius=8)
        self.color = color
        self.max_value = max_value
        self.data: deque[float] = deque([0.0] * chart_points(), maxlen=chart_points())
        self.canvas = tk.Canvas(
            self, height=height, bg=background, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="x", expand=True)
        self.bind("<Configure>", lambda _event=None: schedule_paint(self, self._paint, 120))

    def push(self, value: float) -> None:
        target = chart_points()
        if self.data.maxlen != target:
            self.data = deque(list(self.data)[-target:], maxlen=target)
        self.data.append(float(value))
        schedule_paint(self, self._paint, 90)

    def _paint(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        width = max(20, canvas.winfo_width())
        height = max(18, canvas.winfo_height())
        for fraction in (0.33, 0.66):
            canvas.create_line(
                0, height * fraction, width, height * fraction,
                fill=shade(COLORS["border"], 1.25), width=1,
            )
        points = []
        for index, value in enumerate(self.data):
            x = index / (len(self.data) - 1) * width
            y = height - 3 - min(1.0, max(0.0, value / self.max_value)) * (height - 9)
            points.append((x, y))
        coords = [coordinate for point in points for coordinate in point]
        if len(coords) >= 4:
            if not LOW_INK and not HIGH_CONTRAST:
                canvas.create_polygon(
                    [points[0][0], height] + coords + [points[-1][0], height],
                    fill=tint(self.color, 0.16), outline="", smooth=True,
                )
                canvas.create_line(coords, fill=tint(self.color, 0.45), width=5, smooth=True)
            canvas.create_line(
                coords, fill=self.color, width=1 if LOW_INK else 2, smooth=True
            )
        last_x, last_y = points[-1]
        if not LOW_INK and not HIGH_CONTRAST:
            canvas.create_oval(
                last_x - 5, last_y - 5, last_x + 5, last_y + 5,
                fill=tint(self.color, 0.25), outline="",
            )
        canvas.create_oval(
            last_x - 2.5, last_y - 2.5, last_x + 2.5, last_y + 2.5,
            fill=self.color, outline="",
        )


class FreedChart(ctk.CTkFrame):
    """Cumul réel de l'espace libéré, alimenté par clean_history."""

    def __init__(
        self, master, height: int = 116, max_points: int = 60,
        title: str = "ESPACE LIBÉRÉ  /  CUMUL RÉEL", empty_text: str | None = None,
    ) -> None:
        super().__init__(
            master, fg_color=COLORS["panel"], corner_radius=12,
            border_width=1, border_color=COLORS["border"],
        )
        self.max_points = max_points
        self.points: list[dict] = []
        self.empty_text = empty_text or (
            "Aucun nettoyage enregistré pour le moment.\n"
            "Le graphique se remplira après une opération réelle."
        )
        self.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text=title, font=FONT_TINY,
            text_color=COLORS["text_muted"], anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self.total_label = ctk.CTkLabel(
            header, text="0 o", font=FONT_UI_BOLD, text_color=COLORS["accent"]
        )
        self.total_label.grid(row=0, column=1, sticky="e")

        self.empty_label = ctk.CTkLabel(
            self,
            text=self.empty_text,
            font=FONT_TINY, text_color=COLORS["text_muted"],
            justify="left", anchor="w", wraplength=300,
        )
        self.empty_label.grid(row=1, column=0, sticky="w", padx=14, pady=(4, 12))

        self.canvas = tk.Canvas(
            self, height=height, bg=COLORS["panel"], highlightthickness=0, bd=0
        )
        self.canvas.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))
        self.canvas.grid_remove()
        self.canvas.bind("<Configure>", lambda _event=None: schedule_paint(self, self._paint, 120))

    def refresh(self) -> None:
        """Relit l'historique (jamais de valeurs fabriquées) et redessine."""
        self.set_points(clean_history.cumulative_points()[-self.max_points:])

    def set_points(self, points: list[dict]) -> None:
        """Affiche une série réelle fournie par l'appelant (ex. 30 jours)."""
        self.points = list(points)
        total = self.points[-1]["cumulative"] if self.points else 0
        self.total_label.configure(text=f"{format_size(total)} cumulés")
        if not self.points:
            self.canvas.grid_remove()
            self.empty_label.configure(text=self.empty_text)
            self.empty_label.grid()
        else:
            self.empty_label.grid_remove()
            self.canvas.grid()
            schedule_paint(self, self._paint, 40)

    def _paint(self) -> None:
        if PAINT_PAUSED or not self.points:
            return
        canvas = self.canvas
        canvas.delete("all")
        width = max(80, canvas.winfo_width())
        height = max(50, canvas.winfo_height())
        maximum = max(1, self.points[-1]["cumulative"])
        for fraction in ((0.5,) if LOW_INK else (0.25, 0.5, 0.75)):
            y = 16 + fraction * (height - 32)
            canvas.create_line(
                6, y, width - 6, y, fill=shade(COLORS["border"], 1.25), width=1
            )
        coords: list[float] = []
        for index, point in enumerate(self.points):
            x = 6 + index / max(1, len(self.points) - 1) * (width - 12)
            y = height - 16 - point["cumulative"] / maximum * (height - 32)
            coords.extend((x, y))
        if len(coords) >= 4:
            if not LOW_INK and not HIGH_CONTRAST:
                canvas.create_polygon(
                    [coords[0], height - 16] + coords + [coords[-2], height - 16],
                    fill=tint(COLORS["accent"], 0.16), outline="", smooth=True,
                )
                canvas.create_line(
                    coords, fill=tint(COLORS["accent"], 0.45), width=5, smooth=True
                )
            canvas.create_line(
                coords, fill=COLORS["accent"], width=1 if LOW_INK else 2, smooth=True
            )
        canvas.create_text(
            6, 7, text=format_size(maximum), anchor="w",
            fill=COLORS["text_muted"], font=FONT_TINY,
        )
        canvas.create_text(
            6, height - 5, text="0", anchor="sw",
            fill=COLORS["text_muted"], font=FONT_TINY,
        )
        first = self.points[0]["timestamp"][5:16]
        last = self.points[-1]["timestamp"][5:16]
        canvas.create_text(
            width - 6, height - 5, text=f"{first} → {last}", anchor="se",
            fill=COLORS["text_muted"], font=FONT_TINY,
        )


class FreedDonut(ctk.CTkFrame):
    """Donut réel des octets libérés, alimenté par clean_history.

    Les parts sont fournies par l'appelant (catégories déduites des sources
    ``tache:<id>``) : aucun chiffre n'est calculé ou inventé ici, seule la
    géométrie des arcs est dérivée des octets reçus.
    """

    def __init__(
        self, master, height: int = 230,
        empty_text: str | None = None,
    ) -> None:
        super().__init__(
            master, fg_color=COLORS["panel"], corner_radius=12,
            border_width=1, border_color=COLORS["border"],
        )
        self.grid_columnconfigure(0, weight=1)
        self.slices: list[dict] = []
        self.total_freed = 0
        self.empty_text = empty_text or "Aucun nettoyage pour le moment"
        self.empty_label = ctk.CTkLabel(
            self, text=self.empty_text, font=FONT_UI,
            text_color=COLORS["text_muted"], anchor="w", wraplength=280,
        )
        self.empty_label.grid(row=0, column=0, sticky="w", padx=14, pady=18)
        self.canvas = tk.Canvas(
            self, height=height, bg=COLORS["panel"], highlightthickness=0, bd=0
        )
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.canvas.grid_remove()
        self.canvas.bind(
            "<Configure>", lambda _event=None: schedule_paint(self, self._paint, 120)
        )

    def set_slices(self, slices: list[dict], total_freed: int = 0) -> None:
        """Affiche des tranches réelles ; état vide explicite sinon."""
        self.slices = list(slices)
        self.total_freed = max(0, int(total_freed))
        if not self.slices:
            self.canvas.grid_remove()
            self.empty_label.configure(text=self.empty_text)
            self.empty_label.grid()
        else:
            self.empty_label.grid_remove()
            self.canvas.grid()
            schedule_paint(self, self._paint, 40)

    def _paint(self) -> None:
        if PAINT_PAUSED or not self.slices:
            return
        canvas = self.canvas
        canvas.delete("all")
        width = max(80, canvas.winfo_width())
        height = max(80, canvas.winfo_height())
        diameter = max(60, min(width, height) - 16)
        left = (width - diameter) / 2
        top = (height - diameter) / 2
        box = (left, top, left + diameter, top + diameter)
        total = sum(max(0, int(item["freed_bytes"])) for item in self.slices)
        if total <= 0:
            return
        canvas.create_oval(
            *box, outline=COLORS["border"], width=2 if HIGH_CONTRAST else 1
        )
        start = -90.0
        for item in self.slices:
            value = max(0, int(item["freed_bytes"]))
            if value <= 0:
                continue
            extent = value / total * 360.0
            canvas.create_arc(
                *box, start=start, extent=extent, style="pieslice",
                fill=item.get("color", COLORS["accent"]),
                outline=COLORS["bg"] if not HIGH_CONTRAST else COLORS["border"],
                width=2 if HIGH_CONTRAST else 1,
            )
            start += extent
        inner = diameter * (0.48 if not LOW_INK else 0.42)
        canvas.create_oval(
            width / 2 - inner / 2, height / 2 - inner / 2,
            width / 2 + inner / 2, height / 2 + inner / 2,
            fill=COLORS["panel"], outline=COLORS["border"],
            width=2 if HIGH_CONTRAST else 1,
        )
        canvas.create_text(
            width / 2, height / 2 - 8, text=format_size(self.total_freed),
            font=FONT_UI_BOLD, fill=COLORS["text"],
        )
        canvas.create_text(
            width / 2, height / 2 + 12, text="LIBÉRÉS",
            font=FONT_TINY, fill=COLORS["text_muted"],
        )


class ModernList(ctk.CTkFrame):
    """Liste scrollable dessinée sur Canvas : lignes arrondies, barres, survol."""

    def __init__(
        self,
        master,
        columns: list[dict],
        row_height: int = 38,
        height: int = 320,
        on_select=None,
        on_double=None,
        on_key=None,
    ) -> None:
        super().__init__(master, fg_color=COLORS["panel"], corner_radius=12)
        self.columns = columns
        self.row_height = row_height
        self.rows: list[dict] = []
        self.show_header = True
        self.selected: int | None = None
        self.hovered: int | None = None
        self.on_select = on_select
        self.on_double = on_double
        self.on_key = on_key

        self.canvas = tk.Canvas(
            self, height=height, bg=COLORS["panel"], highlightthickness=0, bd=0
        )
        self.scrollbar = ctk.CTkScrollbar(
            self, orientation="vertical", command=self.canvas.yview,
            width=8, fg_color=COLORS["panel"], button_color=COLORS["border"],
            button_hover_color=tint(COLORS["accent"], 0.7),
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        self.scrollbar.pack(side="right", fill="y", pady=10, padx=(4, 8))

        self.canvas.bind("<Configure>", lambda _event=None: schedule_paint(self, self._paint, 120))
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<ButtonPress-1>", self._on_click)
        self.canvas.bind("<Double-Button-1>", self._on_double)
        for keysym in ("<Up>", "<Down>", "<Left>", "<Right>", "<Return>"):
            self.canvas.bind(keysym, self._on_key)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda _event=None: self._clear_hover())

    # ------------------------------------------------------------------
    def set_rows(self, rows: list[dict]) -> None:
        self.rows = rows
        if self.selected is not None and self.selected >= len(rows):
            self.selected = None
        schedule_paint(self, self._paint, 45)

    def select_index(self, index: int | None) -> None:
        """Sélectionne une ligne par programme (navigation clavier)."""
        self.selected = (
            index if isinstance(index, int) and 0 <= index < len(self.rows) else None
        )
        if self.selected is not None:
            self.canvas.yview_moveto(
                max(0.0, (self.selected * self.row_height - 4) / max(1, len(self.rows) * self.row_height))
            )
        schedule_paint(self, self._paint, 30)
        if self.selected is not None and self.on_select:
            self.on_select(self.rows[self.selected])

    def _on_key(self, event) -> None:
        keysym = str(getattr(event, "keysym", ""))
        if self.on_key is not None:
            self.on_key(keysym)
        elif keysym in ("<Up>", "<Down>"):
            current = self.selected if self.selected is not None else -1
            delta = -1 if keysym == "<Up>" else 1
            self.select_index(max(0, min(len(self.rows) - 1, current + delta)))

    def _index_at(self, event) -> int | None:
        offset = 30 if self.show_header else 4
        y = self.canvas.canvasy(event.y) - offset
        if y < 0:
            return None
        index = int(y // self.row_height)
        return index if 0 <= index < len(self.rows) else None

    def _on_wheel(self, event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_click(self, event) -> None:
        self.canvas.focus_set()
        index = self._index_at(event)
        self.selected = index
        schedule_paint(self, self._paint, 25)
        if self.on_select and index is not None:
            self.on_select(self.rows[index])

    def _on_double(self, event) -> None:
        index = self._index_at(event)
        if self.on_double and index is not None:
            self.on_double(self.rows[index])

    def _on_motion(self, event) -> None:
        index = self._index_at(event)
        if index != self.hovered:
            self.hovered = index
            schedule_paint(self, self._paint, 60)

    def _clear_hover(self) -> None:
        if self.hovered is not None:
            self.hovered = None
            schedule_paint(self, self._paint, 60)

    # ------------------------------------------------------------------
    def _paint(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        width = max(60, canvas.winfo_width())

        # Largeurs : proportionnelles sauf largeur fixe explicite
        explicit = sum(column.get("width", 0) for column in self.columns)
        remaining = max(40, width - 16 - explicit)
        flexible = sum(1 for column in self.columns if not column.get("width"))
        flex_width = remaining / max(1, flexible)
        layout: list[tuple[dict, float, float]] = []
        cursor = 12.0
        for column in self.columns:
            column_width = column.get("width") or flex_width
            layout.append((column, cursor, column_width))
            cursor += column_width

        offset = 30 if self.show_header else 4
        total_height = offset + len(self.rows) * self.row_height + 10
        canvas.configure(scrollregion=(0, 0, width, total_height))

        if self.show_header:
            for column, x, column_width in layout:
                canvas.create_text(
                    x, 14, text=str(column.get("label", "")).upper(),
                    anchor="w", fill=COLORS["text_muted"], font=FONT_TINY,
                )
            canvas.create_line(8, 27, width - 8, 27, fill=COLORS["border"], width=1)

        top_fraction, bottom_fraction = canvas.yview()
        start = max(0, int(top_fraction * len(self.rows)) - 1)
        end = min(len(self.rows), int(bottom_fraction * len(self.rows)) + 2)

        for index in range(start, end):
            row = self.rows[index]
            y1 = offset + index * self.row_height
            y2 = y1 + self.row_height - 4
            if index == self.selected:
                background = tint(COLORS["accent"], 0.20)
                border = COLORS["accent"]
            elif index == self.hovered:
                background = shade(COLORS["border"], 1.2)
                border = shade(COLORS["border"], 1.5)
            else:
                background = COLORS["panel_light"] if index % 2 == 0 else COLORS["panel"]
                border = None
            if index == self.selected or index == self.hovered:
                round_rect(canvas, 2, y1, width - 2, y2, radius=8,
                           fill=background, outline=border, width=1)
            else:
                canvas.create_rectangle(
                    2, y1, width - 2, y2, fill=background, outline=""
                )

            for column, x, column_width in layout:
                key = column["key"]
                value = row.get(key, "")
                kind = column.get("kind", "text")
                center_y = (y1 + y2) / 2
                if kind == "text":
                    color = column.get("color", COLORS["text"])
                    if isinstance(color, str) and color.startswith("dynamic"):
                        color = row.get("color", COLORS["text"])
                    canvas.create_text(
                        x, center_y, text=str(value), anchor="w",
                        fill=color, font=column.get("font", FONT_UI),
                    )
                elif kind == "bar":
                    maximum = max(1.0, float(column.get("max", 100)))
                    fraction = min(1.0, max(0.0, float(value) / maximum))
                    bar_width = max(20, column_width - 16)
                    canvas.create_rectangle(
                        x, center_y - 4, x + bar_width, center_y + 4,
                        fill=shade(COLORS["border"], 1.05), outline="",
                    )
                    if fraction > 0:
                        canvas.create_rectangle(
                            x, center_y - 4, x + bar_width * fraction, center_y + 4,
                            fill=column.get("color", COLORS["accent"]), outline="",
                        )
                    canvas.create_text(
                        x + bar_width + 6, center_y,
                        text=column.get("suffix", ""),
                        anchor="w", fill=COLORS["text_muted"], font=FONT_TINY,
                    )
                elif kind == "dot":
                    color = value if isinstance(value, str) else COLORS["green"]
                    canvas.create_oval(
                        x + 2, center_y - 4, x + 10, center_y + 4,
                        fill=color, outline="",
                    )


class NetworkCard(ctk.CTkFrame):
    """Carte réseau : débit descendant / montant + courbes + infos Wi-Fi."""

    def __init__(self, master) -> None:
        super().__init__(
            master, fg_color=COLORS["panel"], corner_radius=16,
            border_width=1, border_color=COLORS["border"],
        )
        self.grid_columnconfigure(0, weight=1)
        GradientStrip(self, COLORS["green"]).grid(
            row=0, column=0, sticky="ew", padx=14, pady=(0, 10)
        )
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=1, column=0, sticky="ew", padx=16)
        ctk.CTkLabel(
            header, text=rtl_tr("RÉSEAU / WI-FI"), font=FONT_UI_BOLD,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(),
            justify=rtl_justify(),
        ).pack(side="right" if rtl_anchor() == "e" else "left")
        self.ssid = ctk.CTkLabel(
            header, text="—", font=FONT_TINY, text_color=COLORS["accent"],
            anchor=rtl_anchor(),
        )
        self.ssid.pack(side="left" if rtl_anchor() == "e" else "right")

        speeds = ctk.CTkFrame(self, fg_color="transparent")
        speeds.grid(row=2, column=0, sticky="ew", padx=16, pady=(8, 0))
        speeds.grid_columnconfigure((0, 1), weight=1)
        self.down = ctk.CTkLabel(
            speeds, text="↓ 0 o/s", font=FONT_MONO,
            text_color=COLORS["green"], anchor=rtl_anchor(),
        )
        self.down.grid(row=0, column=0, sticky=rtl_anchor())
        self.up = ctk.CTkLabel(
            speeds, text="↑ 0 o/s", font=FONT_MONO,
            text_color=COLORS["purple"], anchor=rtl_anchor(),
        )
        self.up.grid(row=0, column=1, sticky=rtl_anchor())

        self.down_chart = MiniChart(self, color=COLORS["green"], height=42, max_value=2_000_000)
        self.down_chart.grid(row=3, column=0, sticky="ew", padx=16, pady=(8, 0))
        self.up_chart = MiniChart(self, color=COLORS["purple"], height=42, max_value=2_000_000)
        self.up_chart.grid(row=4, column=0, sticky="ew", padx=16, pady=(4, 8))
        self.info = ctk.CTkLabel(
            self, text="—", font=FONT_TINY,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(),
            justify=rtl_justify(),
        )
        self.info.grid(row=5, column=0, sticky="ew", padx=16, pady=(0, 14))

    def update(self, data: dict) -> None:
        from .utils import format_size

        self.ssid.configure(text=str(data.get("net_ssid", "—"))[:24])
        self.down.configure(text=f"↓  {format_size(data.get('net_down', 0))}/s")
        self.up.configure(text=f"↑  {format_size(data.get('net_up', 0))}/s")
        self.down_chart.push(float(data.get("net_down", 0)))
        self.up_chart.push(float(data.get("net_up", 0)))
        signal = data.get("net_signal")
        self.info.configure(
            text=(
                f"Signal {signal} %   •   {data.get('net_interface', '—')}   •   "
                f"total {format_size(data.get('net_total_down', 0))}"
            )
            if signal is not None
            else f"{data.get('net_interface', '—')}   •   total {format_size(data.get('net_total_down', 0))}"
        )


class StatCard(ctk.CTkFrame):
    """Carte métrique avec bande dégradée, jauge animée et courbe."""

    def __init__(
        self, master, title: str, color: str, detail: str = "", suffix: str = "%"
    ) -> None:
        super().__init__(
            master, fg_color=COLORS["panel"], corner_radius=16,
            border_width=1, border_color=COLORS["border"],
        )
        self.color = color
        self.grid_columnconfigure(1, weight=1)
        GradientStrip(self, color).grid(
            row=0, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 10)
        )
        ctk.CTkLabel(
            self, text=rtl_tr(title).upper(), font=FONT_UI_BOLD,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(),
            justify=rtl_justify(),
        ).grid(row=1, column=0, columnspan=2, sticky="ew", padx=16)

        self.gauge = NeonGauge(self, color=color, size=132, suffix=suffix)
        self.gauge.grid(row=2, column=0, padx=(12, 2), pady=10)

        side = ctk.CTkFrame(self, fg_color="transparent")
        side.grid(row=2, column=1, sticky="nsew", padx=(2, 14), pady=10)
        side.grid_columnconfigure(0, weight=1)
        self.detail = ctk.CTkLabel(
            side, text=detail, font=FONT_TINY,
            text_color=COLORS["text_muted"], anchor=rtl_anchor(),
            justify=rtl_justify(), wraplength=180,
        )
        self.detail.grid(row=0, column=0, sticky=f"n{rtl_anchor()}")
        self.chart = MiniChart(side, color=color, height=52)
        self.chart.grid(row=1, column=0, sticky="ew", pady=(8, 0))

    def update(self, value: float | None, detail: str, available: bool = True) -> None:
        self.gauge.set_target(value, available)
        self.detail.configure(text=detail)
        self.chart.push(0.0 if value is None else value)


# ---------------------------------------------------------------------------
# 5.5.0 — visualisations en lecture seule, alimentées par des tailles réelles.
# Aucune de ces classes n'expose d'action destructive.
# ---------------------------------------------------------------------------
_TILE_ROLES = ("accent", "green", "info", "purple", "orange", "pink", "danger", "warning")


def treemap_layout(tiles: list[dict], x: float, y: float, width: float, height: float) -> list[dict]:
    """Découpage alterné (slice-and-dice) borné par le nombre de tuiles."""
    regions: list[dict] = []
    total = sum(max(0, int(item["size"])) for item in tiles)
    if total <= 0 or width <= 0 or height <= 0:
        return regions

    def split(items: list[dict], bx: float, by: float, bw: float, bh: float) -> None:
        if not items:
            return
        if len(items) == 1:
            regions.append({"tile": items[0], "x": bx, "y": by, "w": bw, "h": bh})
            return
        block_total = sum(max(0, int(item["size"])) for item in items)
        if block_total <= 0:
            return
        horizontal = bw >= bh
        extent = bw if horizontal else bh
        half = block_total / 2
        accumulated = 0
        pivot = 0
        for index, item in enumerate(items[:-1]):
            accumulated += max(0, int(item["size"]))
            pivot = index + 1
            if accumulated >= half:
                break
        first_total = sum(max(0, int(item["size"])) for item in items[:pivot])
        first_extent = extent * first_total / block_total
        if horizontal:
            split(items[:pivot], bx, by, first_extent, bh)
            split(items[pivot:], bx + first_extent, by, bw - first_extent, bh)
        else:
            split(items[:pivot], bx, by, bw, first_extent)
            split(items[pivot:], bx, by + first_extent, bw, bh - first_extent)

    split(list(tiles), float(x), float(y), float(width), float(height))
    return regions


class FolderTreemap(ctk.CTkFrame):
    """Treemap des dossiers les plus lourds, dessinée sur Canvas."""

    def __init__(
        self, master, height: int = 300, max_tiles: int | None = None,
        empty_text: str | None = None,
    ) -> None:
        super().__init__(
            master, fg_color=COLORS["panel"], corner_radius=12,
            border_width=1, border_color=COLORS["border"],
        )
        self.max_tiles = max(1, int(max_tiles or config.HEATMAP_MAX_FOLDERS))
        self.tiles: list[dict] = []
        self.total_bytes = 0
        self.truncated = False
        self.root = ""
        self._regions: list[dict] = []
        self._hover: int | None = None
        self.empty_text = empty_text or (
            "Aucun dossier mesuré.\nChoisis une racine puis lance l'analyse."
        )
        self.status = ctk.CTkLabel(
            self, text="", font=FONT_TINY, text_color=COLORS["text_muted"],
            anchor="w", justify="left",
        )
        self.status.pack(fill="x", padx=12, pady=(8, 2))
        self.empty_label = ctk.CTkLabel(
            self, text=self.empty_text, font=FONT_UI,
            text_color=COLORS["text_muted"], anchor="w", justify="left",
        )
        self.empty_label.pack(fill="x", padx=14, pady=24)
        self.canvas = tk.Canvas(
            self, height=height, bg=COLORS["panel"], highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.canvas.pack_forget()
        self.canvas.bind("<Configure>", lambda _event=None: schedule_paint(self, self._paint, 120))
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        attach_tooltip(self.canvas, "")

    def set_folders(
        self, folders: list[dict], total_bytes: int = 0,
        truncated: bool = False, root: str = "",
    ) -> None:
        """Affiche des dossiers réels ; état vide explicite sinon."""
        candidates: list[dict] = []
        for item in folders if isinstance(folders, list) else []:
            if not isinstance(item, dict):
                continue
            try:
                size = max(0, int(item.get("size", 0)))
            except (TypeError, ValueError):
                continue
            try:
                files = max(0, int(item.get("files", 0) or 0))
            except (TypeError, ValueError):
                files = 0
            candidates.append(
                {
                    "name": str(item.get("name", "—"))[:120],
                    "path": str(item.get("path", ""))[:260],
                    "size": size,
                    "files": files,
                    "children": item.get("children") if isinstance(item.get("children"), list) else [],
                }
            )
        candidates.sort(key=lambda item: item["size"], reverse=True)
        self.tiles = candidates[: self.max_tiles]
        try:
            self.total_bytes = max(0, int(total_bytes or 0))
        except (TypeError, ValueError):
            self.total_bytes = 0
        self.truncated = bool(truncated)
        self.root = str(root or "")[:260]
        note = "  ·  LIMITE ATTEINTE (total partiel)" if self.truncated else ""
        self.status.configure(
            text=(
                f"{len(self.tiles)} dossier(s) affiché(s)  ·  "
                f"{format_size(self.total_bytes)} mesurés  ·  "
                f"{self.root or 'racine inconnue'}{note}"
            )
        )
        self._hover = None
        if not self.tiles:
            self.canvas.pack_forget()
            self.empty_label.pack(fill="x", padx=14, pady=24)
            return
        self.empty_label.pack_forget()
        self.canvas.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        schedule_paint(self, self._paint, 40)

    def _on_motion(self, event) -> None:
        index = None
        for number, region in enumerate(self._regions):
            if (
                region["x"] <= event.x <= region["x"] + region["w"]
                and region["y"] <= event.y <= region["y"] + region["h"]
            ):
                index = number
                break
        if index == self._hover:
            return
        self._hover = index
        if index is None:
            attach_tooltip(self.canvas, "")
        else:
            tile = self._regions[index]["tile"]
            detail = (
                f"{tile['name']}\n{tile['path']}\n"
                f"{format_size(tile['size'])}  ·  {tile['files']} fichier(s)"
            )
            attach_tooltip(self.canvas, detail)
        schedule_paint(self, self._paint, 60)

    def _on_leave(self, _event=None) -> None:
        if self._hover is not None:
            self._hover = None
            attach_tooltip(self.canvas, "")
            schedule_paint(self, self._paint, 60)

    def _paint(self) -> None:
        if PAINT_PAUSED or not self.tiles:
            return
        canvas = self.canvas
        canvas.delete("all")
        width = max(60, canvas.winfo_width())
        height = max(50, canvas.winfo_height())
        self._regions = treemap_layout(self.tiles, 3, 3, width - 6, height - 6)
        for index, region in enumerate(self._regions):
            tile = region["tile"]
            left, top = region["x"], region["y"]
            right = left + region["w"]
            bottom = top + region["h"]
            role = _TILE_ROLES[index % len(_TILE_ROLES)]
            color = COLORS.get(role, COLORS["accent"])
            fill = color if HIGH_CONTRAST else tint(color, 0.42)
            outline = COLORS["text"] if index == self._hover else COLORS["border"]
            round_rect(
                canvas, left, top, right, bottom,
                radius=6, fill=fill, outline=outline,
                width=2 if index == self._hover or HIGH_CONTRAST else 1,
            )
            if region["w"] > 64 and region["h"] > 26:
                canvas.create_text(
                    left + 7, top + 12, text=tile["name"], anchor="w",
                    fill=COLORS["text"], font=FONT_TINY,
                )
            if region["w"] > 76 and region["h"] > 44:
                canvas.create_text(
                    left + 7, top + 28,
                    text=f"{format_size(tile['size'])}  ·  {tile['files']} f.",
                    anchor="w", fill=COLORS["text_muted"], font=FONT_TINY,
                )


class HourlyBars(ctk.CTkFrame):
    """Barres 0h–23h alimentées par ``clean_history.hourly_distribution()``."""

    def __init__(self, master, height: int = 170, empty_text: str | None = None) -> None:
        super().__init__(
            master, fg_color=COLORS["panel"], corner_radius=12,
            border_width=1, border_color=COLORS["border"],
        )
        self.buckets: list[dict] = []
        self.total_freed = 0
        self.operations = 0
        self._hover: int | None = None
        self._slots: list[dict] = []
        self.empty_text = empty_text or (
            "Aucun nettoyage enregistré.\nLes 24 heures restent à zéro."
        )
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=12, pady=(8, 2))
        self.total_label = ctk.CTkLabel(
            header, text="0 o  ·  0 opération", font=FONT_TINY,
            text_color=COLORS["text_muted"], anchor="w",
        )
        self.total_label.pack(side="left")
        self.empty_label = ctk.CTkLabel(
            self, text=self.empty_text, font=FONT_UI,
            text_color=COLORS["text_muted"], anchor="w", justify="left",
        )
        self.empty_label.pack(fill="x", padx=14, pady=22)
        self.canvas = tk.Canvas(
            self, height=height, bg=COLORS["panel"], highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="x", padx=8, pady=(0, 8))
        self.canvas.pack_forget()
        self.canvas.bind("<Configure>", lambda _event=None: schedule_paint(self, self._paint, 120))
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        attach_tooltip(self.canvas, "")

    def set_distribution(self, distribution: dict) -> None:
        """Affiche 24 buckets réels ; état vide honnête s'il n'y a rien."""
        raw = distribution.get("by_hour") if isinstance(distribution, dict) else None
        buckets = [
            {"hour": hour, "freed_bytes": 0, "operations": 0}
            for hour in range(24)
        ]
        for item in raw if isinstance(raw, list) else []:
            if not isinstance(item, dict):
                continue
            try:
                hour = int(item.get("hour", -1))
                freed = max(0, int(item.get("freed_bytes", 0) or 0))
                operations = max(0, int(item.get("operations", 0) or 0))
            except (TypeError, ValueError):
                continue
            if 0 <= hour <= 23:
                buckets[hour] = {
                    "hour": hour,
                    "freed_bytes": freed,
                    "operations": operations,
                }
        self.buckets = buckets
        try:
            self.total_freed = (
                max(0, int(distribution.get("total_freed", 0) or 0))
                if isinstance(distribution, dict) else 0
            )
        except (TypeError, ValueError):
            self.total_freed = 0
        self.operations = sum(item["operations"] for item in buckets)
        self.total_label.configure(
            text=(
                f"{format_size(self.total_freed)}  ·  {self.operations} opération(s) "
                f"·  {sum(1 for item in buckets if item['operations'])} heure(s) active(s)"
            )
        )
        self._hover = None
        if self.operations == 0:
            self.canvas.pack_forget()
            self.empty_label.pack(fill="x", padx=14, pady=22)
            return
        self.empty_label.pack_forget()
        self.canvas.pack(fill="x", padx=8, pady=(0, 8))
        schedule_paint(self, self._paint, 40)

    def _on_motion(self, event) -> None:
        index = None
        for number, slot in enumerate(self._slots):
            if slot["x"] <= event.x <= slot["x"] + slot["w"]:
                index = number
                break
        if index == self._hover:
            return
        self._hover = index
        if index is None:
            attach_tooltip(self.canvas, "")
        else:
            item = self.buckets[index]
            attach_tooltip(
                self.canvas,
                f"{item['hour']:02d}h – {(item['hour'] + 1) % 24:02d}h  ·  "
                f"{item['operations']} opération(s)  ·  "
                f"{format_size(item['freed_bytes'])} libérés",
            )
        schedule_paint(self, self._paint, 60)

    def _on_leave(self, _event=None) -> None:
        if self._hover is not None:
            self._hover = None
            attach_tooltip(self.canvas, "")
            schedule_paint(self, self._paint, 60)

    def _paint(self) -> None:
        if PAINT_PAUSED or not self.buckets or self.operations == 0:
            return
        canvas = self.canvas
        canvas.delete("all")
        width = max(120, canvas.winfo_width())
        height = max(60, canvas.winfo_height())
        slot_width = (width - 12) / 24
        plot_bottom = height - 20
        maximum = max(1, max(item["freed_bytes"] for item in self.buckets))
        self._slots = []
        for index, item in enumerate(self.buckets):
            left = 6 + index * slot_width
            slot_width_safe = max(1.0, slot_width - 2)
            bar_height = item["freed_bytes"] / maximum * (plot_bottom - 12)
            top = plot_bottom - bar_height
            color = COLORS["green"] if index == self._hover else COLORS["accent"]
            canvas.create_rectangle(
                left, top, left + slot_width_safe, plot_bottom,
                fill=color, outline=COLORS["border"],
                width=1 if HIGH_CONTRAST else 0,
            )
            self._slots.append({"x": left, "w": slot_width_safe})
            if index % 4 == 0:
                canvas.create_text(
                    left + slot_width_safe / 2, height - 9, text=f"{index:02d}h",
                    anchor="n", fill=COLORS["text_muted"], font=FONT_TINY,
                )
        canvas.create_text(
            6, 6, text=format_size(maximum), anchor="nw",
            fill=COLORS["text_muted"], font=FONT_TINY,
        )
