"""Détection et charge GPU (NVIDIA via nvidia-smi, sinon compteurs Windows)."""

from __future__ import annotations

import shutil
import subprocess
import time
from dataclasses import dataclass

from .utils import run_command

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class GPUInfo:
    name: str
    usage: float | None = None
    vram_used_mb: float | None = None
    vram_total_mb: float | None = None
    temperature: float | None = None
    source: str = "—"
    available: bool = False

    def usage_text(self) -> str:
        return f"{self.usage:.0f} %" if self.usage is not None else "—"


class GPUMonitor:
    """Collecte le nom et la charge du GPU avec plusieurs sources en secours."""

    def __init__(self) -> None:
        self._name: str | None = None
        self._nvidia = shutil.which("nvidia-smi") is not None
        self._last_windows_sample: float = 0.0
        self._windows_usage: float | None = None

    # ------------------------------------------------------------------
    def _detect_windows_name(self) -> str:
        script = (
            "Get-CimInstance Win32_VideoController | "
            "Where-Object { $_.Name -notlike '*Virtual*' -and $_.Name -notlike '*Monitor*' } | "
            "Select-Object -First 1 -ExpandProperty Name"
        )
        ok, output = run_command(
            ["powershell", "-NoProfile", "-Command", script], timeout=15
        )
        return output.strip() if ok and output.strip() else "GPU détecté"

    def detect_name(self) -> str:
        if self._name is not None:
            return self._name
        if self._nvidia:
            ok, output = run_command(
                [
                    "nvidia-smi",
                    "--query-gpu=name",
                    "--format=csv,noheader,nounits",
                ],
                timeout=10,
            )
            if ok and output.strip():
                self._name = output.strip().splitlines()[0].strip()
                return self._name
        self._name = self._detect_windows_name()
        return self._name

    # ------------------------------------------------------------------
    def _sample_nvidia(self) -> GPUInfo | None:
        if not self._nvidia:
            return None
        ok, output = run_command(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            timeout=10,
        )
        if not ok or not output.strip():
            return None
        parts = [part.strip() for part in output.splitlines()[0].split(",")]
        if len(parts) < 3:
            return None
        try:
            usage = float(parts[1])
        except ValueError:
            usage = None
        try:
            used = float(parts[2])
        except ValueError:
            used = None
        try:
            total = float(parts[3]) if len(parts) > 3 else None
        except ValueError:
            total = None
        try:
            temp = float(parts[4]) if len(parts) > 4 else None
        except ValueError:
            temp = None
        return GPUInfo(
            name=parts[0],
            usage=usage,
            vram_used_mb=used,
            vram_total_mb=total,
            temperature=temp,
            source="NVIDIA",
            available=True,
        )

    def _sample_windows(self) -> GPUInfo | None:
        """Compteur Windows \\GPU Engine(*)\\Utilization Percentage."""
        now = time.time()
        if self._windows_usage is not None and now - self._last_windows_sample < 2.0:
            return self._build_windows_info(self._windows_usage)

        script = (
            "$s = Get-Counter '\\GPU Engine(*)\\Utilization Percentage' "
            "-ErrorAction SilentlyContinue; "
            "if ($s) { "
            "$v = $s.CounterSamples | "
            "Where-Object { $_.InstanceName -notlike '*idle*' } | "
            "Measure-Object -Property CookedValue -Sum; "
            "Write-Output ([math]::Round($v.Sum,2)) "
            "}"
        )
        ok, output = run_command(
            ["powershell", "-NoProfile", "-Command", script], timeout=12
        )
        if not ok or not output.strip():
            return None
        try:
            # Selon la locale, PowerShell renvoie "18,44" ou "18.44".
            raw = output.strip().splitlines()[0].replace(",", ".")
            usage = max(0.0, min(100.0, float(raw)))
        except ValueError:
            return None
        self._windows_usage = usage
        self._last_windows_sample = now
        return self._build_windows_info(usage)

    def _build_windows_info(self, usage: float) -> GPUInfo:
        return GPUInfo(
            name=self.detect_name(),
            usage=usage,
            source="Compteurs Windows",
            available=True,
        )

    def sample(self) -> GPUInfo:
        info = self._sample_nvidia()
        if info is not None:
            return info
        info = self._sample_windows()
        if info is not None:
            return info
        return GPUInfo(name=self.detect_name(), source="Indisponible", available=False)
