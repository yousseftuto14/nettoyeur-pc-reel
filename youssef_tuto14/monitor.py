"""Service de monitoring en arrière-plan.

Toutes les mesures lentes (GPU via PowerShell, netsh, scan des processus) sont
faites dans un thread dédié. L'interface ne fait que lire un snapshot en mémoire :
elle reste donc fluide même pendant le nettoyage.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime

import psutil

from . import gpu, network, processes, protection, utils


class MonitorService:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._gpu = gpu.GPUMonitor()
        self._net = network.NetworkMonitor()
        self._last_processes = 0.0
        self._last_io = psutil.disk_io_counters()
        self._last_io_time = time.time()
        self._process_snapshot: list[dict] = []
        self._snapshot: dict = {
            "cpu": 0.0, "ram": 0.0, "ram_used": 0, "ram_total": 0,
            "disk": 0.0, "disk_free": 0, "disk_read": 0.0, "disk_write": 0.0,
            "process_count": 0,
            "gpu_name": "—", "gpu_usage": None, "gpu_source": "—",
            "net_down": 0.0, "net_up": 0.0, "net_ssid": "—",
            "net_signal": None, "net_interface": "—", "net_total_down": 0,
            "net_total_up": 0, "uptime": "—", "top": [], "all_processes": [], "time": "",
        }
        self.cycle_ms = 800

    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        processes.prime_cpu()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="YT14-Monitor")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._snapshot)

    # ------------------------------------------------------------------
    def _scan_processes(self) -> None:
        whitelist = protection.load_whitelist()
        current_pid = __import__("os").getpid()
        items: list[dict] = []
        for process in psutil.process_iter(["pid", "name"]):
            try:
                pid = process.pid
                name = process.info.get("name") or ""
                if not name or pid == current_pid:
                    continue
                cpu = process.cpu_percent(interval=None)
                memory = process.memory_info().rss
                protected = processes.is_protected_runtime(name, whitelist)
                items.append(
                    {"pid": pid, "name": name, "cpu": float(cpu),
                     "memory": int(memory), "protected": protected}
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        items.sort(key=lambda item: item["memory"], reverse=True)
        self._process_snapshot = items

    def _loop(self) -> None:
        while not self._stop.is_set():
            started = time.time()
            try:
                cpu = psutil.cpu_percent(interval=None)
                memory = psutil.virtual_memory()
                try:
                    disk = psutil.disk_usage("C:\\")
                except OSError:
                    disk = None

                net = self._net.sample()
                gpu_info = self._gpu.sample()
                io_now = psutil.disk_io_counters()
                io_time = time.time()
                io_elapsed = max(0.01, io_time - self._last_io_time)
                if io_now and self._last_io:
                    read_bps = max(0, io_now.read_bytes - self._last_io.read_bytes) / io_elapsed
                    write_bps = max(0, io_now.write_bytes - self._last_io.write_bytes) / io_elapsed
                else:
                    read_bps = write_bps = 0.0
                self._last_io = io_now
                self._last_io_time = io_time

                now = time.time()
                if now - self._last_processes >= 2.0:
                    self._scan_processes()
                    self._last_processes = now

                with self._lock:
                    self._snapshot = {
                        "cpu": float(cpu),
                        "ram": float(memory.percent),
                        "ram_used": int(memory.used),
                        "ram_total": int(memory.total),
                        "disk": float(disk.percent) if disk else 0.0,
                        "disk_free": int(disk.free) if disk else 0,
                        "disk_read": float(read_bps),
                        "disk_write": float(write_bps),
                        "process_count": len(self._process_snapshot) or len(psutil.pids()),
                        "gpu_name": gpu_info.name,
                        "gpu_usage": gpu_info.usage if gpu_info.available else None,
                        "gpu_source": gpu_info.source,
                        "net_down": float(net.download_bps),
                        "net_up": float(net.upload_bps),
                        "net_ssid": net.ssid,
                        "net_signal": net.signal,
                        "net_interface": net.interface,
                        "net_total_down": int(net.total_down),
                        "net_total_up": int(net.total_up),
                        "uptime": utils.uptime(),
                        "top": list(self._process_snapshot[:12]),
                        "all_processes": list(self._process_snapshot),
                        "time": datetime.now().strftime("%H:%M:%S"),
                    }
            except Exception as exc:
                utils.log(f"Monitor loop : {exc}", "WARNING")

            elapsed = time.time() - started
            self._stop.wait(max(0.02, self.cycle_ms / 1000 - elapsed))
