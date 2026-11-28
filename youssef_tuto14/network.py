"""Compteur réseau / Wi-Fi en temps réel (débit, total, SSID, signal)."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

import psutil

from .utils import run_command


@dataclass
class NetworkInfo:
    ssid: str = "—"
    interface: str = "Réseau"
    signal: int | None = None
    link_speed: str = "—"
    download_bps: float = 0.0   # octets / seconde
    upload_bps: float = 0.0
    total_down: int = 0
    total_up: int = 0
    available: bool = True

    def down_text(self) -> str:
        from .utils import format_size

        return f"{format_size(self.download_bps)}/s"

    def up_text(self) -> str:
        from .utils import format_size

        return f"{format_size(self.upload_bps)}/s"


class NetworkMonitor:
    """Mesure le débit réseau et récupère les infos Wi-Fi via netsh."""

    def __init__(self) -> None:
        self._previous = psutil.net_io_counters(pernic=True)
        self._previous_time = time.time()
        self._wifi_info: dict[str, str | int | None] = {}
        self._last_wifi_refresh = 0.0
        self._wifi_interface = ""

    # ------------------------------------------------------------------
    def _refresh_wifi(self) -> None:
        now = time.time()
        if now - self._last_wifi_refresh < 20.0 and self._wifi_info:
            return
        self._last_wifi_refresh = now
        ok, output = run_command(["netsh", "wlan", "show", "interfaces"], timeout=10)
        if not ok or not output:
            return
        data: dict[str, str | int | None] = {}
        for line in output.splitlines():
            stripped = line.strip()
            lowered = stripped.lower()
            colon = stripped.find(":")
            value = stripped[colon + 1 :].strip() if colon >= 0 else ""

            # netsh utilise des espaces insécables et des caractères locaux :
            # on se base sur le début de ligne + le premier ':' plutôt qu'un regex strict.
            if lowered.startswith("ssid") and colon >= 0:
                data["SSID"] = value
            elif lowered.startswith("signal"):
                match = re.search(r"(\d+)\s*%", stripped)
                if match:
                    data["Signal"] = int(match.group(1))
            elif lowered.startswith("réception") or lowered.startswith("receive rate"):
                match = re.search(r"(\d+)", value)
                if match:
                    data["Link"] = f"{match.group(1)} Mbit/s"
            elif lowered.startswith("nom") and "Interface" not in data and colon >= 0:
                data["Interface"] = value
            elif lowered.startswith("interface name") and colon >= 0:
                data["Interface"] = value
        if data:
            self._wifi_info = data
            self._wifi_interface = str(data.get("Interface", ""))

    # ------------------------------------------------------------------
    def _pick_interface(self) -> tuple[str, object]:
        counters = psutil.net_io_counters(pernic=True)
        candidates = [name for name in counters if not name.startswith("Loopback")]
        preferred = ""
        for name in candidates:
            lowered = name.lower()
            if "wi-fi" in lowered or "wlan" in lowered or "wireless" in lowered:
                preferred = name
                break
        if not preferred and self._wifi_interface:
            for name in candidates:
                if name.lower() == self._wifi_interface.lower():
                    preferred = name
                    break
        if preferred:
            return preferred, counters[preferred]
        total = psutil.net_io_counters()
        return "Toutes les interfaces", total

    # ------------------------------------------------------------------
    def sample(self) -> NetworkInfo:
        self._refresh_wifi()
        interface, counters = self._pick_interface()
        now = time.time()
        elapsed = max(0.001, now - self._previous_time)

        download = 0.0
        upload = 0.0
        previous = self._previous
        if hasattr(counters, "bytes_recv"):
            if interface in previous:
                old = previous[interface]
                download = max(0.0, (counters.bytes_recv - old.bytes_recv) / elapsed)
                upload = max(0.0, (counters.bytes_sent - old.bytes_sent) / elapsed)
            elif hasattr(previous, "bytes_recv"):
                download = max(0.0, (counters.bytes_recv - previous.bytes_recv) / elapsed)
                upload = max(0.0, (counters.bytes_sent - previous.bytes_sent) / elapsed)
            self._previous = psutil.net_io_counters(pernic=True)
            self._previous_time = now

        return NetworkInfo(
            ssid=str(self._wifi_info.get("SSID", "—") or "—"),
            interface=interface,
            signal=self._wifi_info.get("Signal") if isinstance(self._wifi_info.get("Signal"), int) else None,
            link_speed=str(self._wifi_info.get("Link", "—") or "—"),
            download_bps=download,
            upload_bps=upload,
            total_down=int(counters.bytes_recv),
            total_up=int(counters.bytes_sent),
            available=True,
        )
