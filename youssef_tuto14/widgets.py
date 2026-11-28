"""Widgets graphiques néon : jauges circulaires et sparklines temps réel."""

from __future__ import annotations

from collections import deque

import customtkinter as ctk
import tkinter as tk

from .config import COLORS, HISTORY_LENGTH

FONT_MONO_BIG = ("Cascadia Mono", 22, "bold")
FONT_MONO = ("Cascadia Mono", 11)
FONT_SMALL = ("Segoe UI", 11)
FONT_TITLE = ("Segoe UI", 13, "bold")


def _shade(hex_color: str, factor: float) -> str:
    """Assombrit/éclaircit une couleur hexadécimale."""
    hex_color = hex_color.lstrip("#")
    try:
        rgb = [int(hex_color[i : i + 2], 16) for i in (0, 2, 4)]
    except ValueError:
        return "#1B2230"
    return "#" + "".join(f"{max(0, min(255, int(channel * factor))):02x}" for channel in rgb)


class Sparkline(ctk.CTkFrame):
    """Petit graphique en courbe avec remplissage dégradé."""

    def __init__(
        self,
        master,
        color: str = COLORS["accent"],
        height: int = 56,
        bg: str = COLORS["panel_light"],
        max_value: float = 100.0,
    ) -> None:
        super().__init__(master, fg_color=bg, corner_radius=8)
        self.color = color
        self.fill = _shade(color, 0.32)
        self.bg = bg
        self.max_value = max_value
        self.data: deque[float] = deque([0.0] * HISTORY_LENGTH, maxlen=HISTORY_LENGTH)
        self.canvas = tk.Canvas(
            self, height=height, bg=bg, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="x", expand=True, padx=2, pady=2)

    def push(self, value: float) -> None:
        self.data.append(float(value))
        self.redraw()

    def redraw(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        width = max(40, canvas.winfo_width())
        height = max(20, canvas.winfo_height())
        count = len(self.data)
        if count < 2:
            return
        # Lignes de grille discrètes
        for fraction in (0.25, 0.5, 0.75):
            y = height * fraction
            canvas.create_line(0, y, width, y, fill=_shade(self.bg, 1.18), width=1)

        points = []
        for index, value in enumerate(self.data):
            x = (index / (count - 1)) * width
            normalized = max(0.0, min(1.0, value / self.max_value))
            y = height - 4 - normalized * (height - 10)
            points.append((x, y))
        coords = [coord for point in points for coord in point]
        if len(coords) >= 4:
            canvas.create_line(coords, fill=self.fill, width=6, smooth=True)
            canvas.create_line(coords, fill=self.color, width=2, smooth=True)
        last_x, last_y = points[-1]
        canvas.create_oval(
            last_x - 3, last_y - 3, last_x + 3, last_y + 3,
            fill=self.color, outline="",
        )


class Gauge(ctk.CTkFrame):
    """Jauge circulaire 270° avec valeur centrale."""

    def __init__(
        self,
        master,
        color: str = COLORS["accent"],
        size: int = 112,
        bg: str = COLORS["panel"],
    ) -> None:
        super().__init__(master, fg_color=bg)
        self.color = color
        self.size = size
        self.canvas = tk.Canvas(
            self, width=size, height=size, bg=bg, highlightthickness=0, bd=0
        )
        self.canvas.pack()
        self.canvas.create_arc(
            6, 6, size - 6, size - 6,
            start=135, extent=-270,
            style="arc", width=9, outline=_shade(color, 0.22),
        )
        self.value_arc = self.canvas.create_arc(
            6, 6, size - 6, size - 6,
            start=135, extent=0,
            style="arc", width=9, outline=color,
        )
        self.value_text = self.canvas.create_text(
            size / 2, size / 2 - 5, text="0 %",
            font=FONT_MONO_BIG, fill=COLORS["text"],
        )
        self.label_text = self.canvas.create_text(
            size / 2, size / 2 + 20, text="",
            font=FONT_SMALL, fill=COLORS["text_muted"],
        )

    def set(self, value: float | None, label: str = "") -> None:
        if value is None:
            self.canvas.itemconfigure(self.value_arc, extent=0)
            self.canvas.itemconfigure(self.value_text, text="—")
        else:
            percentage = max(0.0, min(100.0, float(value)))
            self.canvas.itemconfigure(self.value_arc, extent=-(percentage / 100) * 270)
            self.canvas.itemconfigure(self.value_text, text=f"{percentage:.0f} %")
        self.canvas.itemconfigure(self.label_text, text=label)


class MetricCard(ctk.CTkFrame):
    """Carte complète : jauge + valeur + graphique + détails."""

    def __init__(
        self,
        master,
        title: str,
        icon: str,
        color: str,
        detail: str = "",
        max_value: float = 100.0,
    ) -> None:
        super().__init__(
            master,
            fg_color=COLORS["panel"],
            corner_radius=16,
            border_width=1,
            border_color=COLORS["border"],
        )
        self.color = color
        self.grid_columnconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(14, 0))
        ctk.CTkLabel(
            header, text=f"{icon}  {title}", font=FONT_TITLE, text_color=COLORS["text"]
        ).pack(side="left")
        self.dot = ctk.CTkLabel(
            header, text="● LIVE", font=FONT_SMALL, text_color=color
        )
        self.dot.pack(side="right")

        self.gauge = Gauge(self, color=color, size=112)
        self.gauge.grid(row=1, column=0, padx=(14, 4), pady=10)

        side = ctk.CTkFrame(self, fg_color="transparent")
        side.grid(row=1, column=1, sticky="nsew", padx=(4, 14), pady=10)
        side.grid_columnconfigure(0, weight=1)
        self.detail_label = ctk.CTkLabel(
            side, text=detail, font=FONT_SMALL,
            text_color=COLORS["text_muted"], anchor="w", justify="left", wraplength=190,
        )
        self.detail_label.grid(row=0, column=0, sticky="w")
        self.spark = Sparkline(self, color=color, height=58, max_value=max_value)
        self.spark.grid(row=2, column=1, sticky="ew", padx=(4, 14), pady=(0, 14))

    def update(self, value: float | None, detail: str) -> None:
        self.gauge.set(value)
        self.detail_label.configure(text=detail)
        self.spark.push(0.0 if value is None else value)


class NetworkCard(ctk.CTkFrame):
    """Carte Wi-Fi : débit descendant / montant + courbes."""

    def __init__(self, master) -> None:
        super().__init__(
            master,
            fg_color=COLORS["panel"],
            corner_radius=16,
            border_width=1,
            border_color=COLORS["border"],
        )
        self.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 4))
        ctk.CTkLabel(
            header, text="📶  Wi-Fi / Réseau", font=FONT_TITLE, text_color=COLORS["text"]
        ).pack(side="left")
        self.ssid_label = ctk.CTkLabel(
            header, text="—", font=FONT_SMALL, text_color=COLORS["accent"]
        )
        self.ssid_label.pack(side="right")

        speeds = ctk.CTkFrame(self, fg_color="transparent")
        speeds.grid(row=1, column=0, sticky="ew", padx=16)
        speeds.grid_columnconfigure((0, 1), weight=1)
        self.down_label = ctk.CTkLabel(
            speeds, text="↓ 0 o/s", font=("Cascadia Mono", 17, "bold"),
            text_color=COLORS["green"], anchor="w",
        )
        self.down_label.grid(row=0, column=0, sticky="w")
        self.up_label = ctk.CTkLabel(
            speeds, text="↑ 0 o/s", font=("Cascadia Mono", 17, "bold"),
            text_color=COLORS["purple"], anchor="w",
        )
        self.up_label.grid(row=0, column=1, sticky="w")

        self.down_spark = Sparkline(self, color=COLORS["green"], height=44, max_value=1_000_000)
        self.down_spark.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 0))
        self.up_spark = Sparkline(self, color=COLORS["purple"], height=44, max_value=1_000_000)
        self.up_spark.grid(row=3, column=0, sticky="ew", padx=16, pady=(4, 6))

        self.info_label = ctk.CTkLabel(
            self, text="—", font=FONT_SMALL, text_color=COLORS["text_muted"], anchor="w"
        )
        self.info_label.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 14))

    def update(self, info) -> None:
        self.ssid_label.configure(text=info.ssid[:28])
        self.down_label.configure(text=f"↓  {info.down_text()}")
        self.up_label.configure(text=f"↑  {info.up_text()}")
        self.down_spark.push(info.download_bps)
        self.up_spark.push(info.upload_bps)
        signal = f"{info.signal} %" if info.signal is not None else "—"
        self.info_label.configure(
            text=f"Signal {signal}   •   {info.link_speed}   •   {info.interface}"
        )
