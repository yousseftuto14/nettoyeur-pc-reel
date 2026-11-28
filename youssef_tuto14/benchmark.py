"""Micro-benchmark local, non destructif et annulable.

Le test ne touche qu'un fichier temporaire créé dans
``%APPDATA%\\The Golden Clean\\benchmark`` et supprimé à la fin, même en cas
d'annulation. Aucun fichier utilisateur ou système n'est modifié, aucun score
comparatif n'est calculé : seules des durées, des débits et des valeurs mémoire
réellement mesurées sont renvoyées.

Le pourcentage de progression est dérivé des octets réellement écrits/lus et
des itérations CPU réellement effectuées. Une petite part (10 %) du total est
réservée à la boucle CPU afin que la barre avance aussi pendant cette phase.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import psutil

from . import config, settings, utils
from .utils import log

SIZES_MB = (16, 64, 256)
MB = 1024 * 1024
CHUNK_BYTES = 1024 * 1024
CPU_ITERATIONS = 2_000_000
CPU_WORK_FRACTION = 0.10
_MASK64 = (1 << 64) - 1


class BenchmarkRunner:
    """Exécute le benchmark dans le thread appelant ; ``cancel()`` l'arrête."""

    def __init__(
        self,
        sizes_mb=SIZES_MB,
        directory: Path | None = None,
        cpu_iterations: int = CPU_ITERATIONS,
    ) -> None:
        sizes: list[int] = []
        for value in sizes_mb:
            try:
                size = int(value)
            except (TypeError, ValueError):
                continue
            if 1 <= size <= 1024 and size not in sizes:
                sizes.append(size)
        self.sizes_mb = tuple(sizes) or tuple(SIZES_MB)
        self.directory = Path(directory) if directory else (config.APP_DATA / "benchmark")
        self.cpu_iterations = max(1, int(cpu_iterations))
        self.cancel_event = threading.Event()
        self.cancelled = False
        self.results: list[dict] = []

    def cancel(self) -> None:
        """Demande l'arrêt ; la fin de phase nettoie le fichier temporaire."""
        self.cancel_event.set()

    def _emit(self, progress, done: float, total: float, message: str) -> None:
        if progress is None:
            return
        pct = min(100, int(done * 100 / max(1.0, total)))
        step = 2 if settings.get_performance_mode() else 1
        previous = self._last_pct
        if pct < previous + step and pct != 100 and message == self._last_message:
            return
        self._last_pct = max(previous, pct)
        self._last_message = message
        try:
            progress(pct, message)
        except Exception:
            pass

    def run(self, progress=None) -> list[dict]:
        """Mesure écriture/lecture séquentielles, boucle CPU et mémoire.

        ``progress`` reçoit ``(pourcentage, message)``. Retourne une liste de
        résultats réels ; ``self.cancelled`` indique si l'opération a été
        interrompue avant la fin.
        """
        self._last_pct = -1
        self._last_message = ""
        self.results = []
        self.cancelled = False
        self.cancel_event.clear()

        io_total = 2 * sum(size * MB for size in self.sizes_mb)
        cpu_units = io_total * CPU_WORK_FRACTION / (1.0 - CPU_WORK_FRACTION)
        total_units = float(io_total + cpu_units)
        done_units = 0.0
        pattern = bytes(range(256)) * (CHUNK_BYTES // 256)

        try:
            if utils.is_path_safe(str(self.directory)):
                self.directory.mkdir(parents=True, exist_ok=True)
            else:
                raise ValueError("Dossier de benchmark refusé par la garde-fou de chemin.")
        except (OSError, ValueError) as exc:
            log(f"Benchmark : dossier indisponible ({exc})", "WARNING")
            self._emit(progress, total_units, total_units, f"Dossier indisponible : {exc}")
            return self.results

        for size in self.sizes_mb:
            if self.cancel_event.is_set():
                self.cancelled = True
                break
            size_bytes = size * MB
            target = self.directory / f"tgc_benchmark_{size}mb.tmp"
            written = 0
            try:
                started = time.perf_counter()
                with target.open("wb") as handle:
                    while written < size_bytes and not self.cancel_event.is_set():
                        block = pattern[: min(CHUNK_BYTES, size_bytes - written)]
                        handle.write(block)
                        written += len(block)
                        done_units += len(block)
                        self._emit(
                            progress, done_units, total_units,
                            f"Écriture {size} Mo — {utils.format_size(written)} / "
                            f"{utils.format_size(size_bytes)}",
                        )
                    handle.flush()
                    os.fsync(handle.fileno())
                write_seconds = max(0.000001, time.perf_counter() - started)
                self.results.append(
                    {
                        "test": "write",
                        "size_mb": size,
                        "bytes": written,
                        "seconds": round(write_seconds, 6),
                        "mb_per_second": round((written / MB) / write_seconds, 2),
                    }
                )

                read_bytes = 0
                started = time.perf_counter()
                if not self.cancel_event.is_set():
                    with target.open("rb") as handle:
                        while not self.cancel_event.is_set():
                            block = handle.read(CHUNK_BYTES)
                            if not block:
                                break
                            read_bytes += len(block)
                            done_units += len(block)
                            self._emit(
                                progress, done_units, total_units,
                                f"Lecture {size} Mo — {utils.format_size(read_bytes)} / "
                                f"{utils.format_size(size_bytes)}",
                            )
                    read_seconds = max(0.000001, time.perf_counter() - started)
                    self.results.append(
                        {
                            "test": "read",
                            "size_mb": size,
                            "bytes": read_bytes,
                            "seconds": round(read_seconds, 6),
                            "mb_per_second": round((read_bytes / MB) / read_seconds, 2),
                        }
                    )
            except OSError as exc:
                log(f"Benchmark {size} Mo : {exc}", "WARNING")
                self.results.append(
                    {"test": "error", "size_mb": size, "detail": str(exc)}
                )
            finally:
                try:
                    target.unlink(missing_ok=True)
                except OSError:
                    pass

        if not self.cancel_event.is_set():
            executed = 0
            accumulator = 0
            step = cpu_units / self.cpu_iterations
            started = time.perf_counter()
            for index in range(self.cpu_iterations):
                if self.cancel_event.is_set() and index % 4096 == 0:
                    break
                accumulator = (
                    accumulator + index * 6364136223846793005 + 1442695040888963407
                ) & _MASK64
                executed = index + 1
                done_units += step
                if executed % 65536 == 0:
                    self._emit(
                        progress, done_units, total_units,
                        f"Boucle CPU entière — {executed} / {self.cpu_iterations} itérations",
                    )
            cpu_seconds = max(0.000001, time.perf_counter() - started)
            self.results.append(
                {
                    "test": "cpu",
                    "iterations": executed,
                    "seconds": round(cpu_seconds, 6),
                    "iterations_per_second": round(executed / cpu_seconds, 2),
                    "checksum": accumulator,  # garantit que la boucle a bien tourné
                }
            )

        try:
            memory = psutil.virtual_memory()
            swap = psutil.swap_memory()
            self.results.append(
                {
                    "test": "memory",
                    "total_bytes": int(memory.total),
                    "available_bytes": int(memory.available),
                    "used_percent": float(memory.percent),
                    "swap_total_bytes": int(swap.total),
                }
            )
        except Exception as exc:
            log(f"Benchmark mémoire indisponible : {exc}", "WARNING")

        if self.cancel_event.is_set():
            self.cancelled = True
            self._emit(
                progress, total_units, total_units, "Annulé — fichier temporaire supprimé."
            )
        else:
            self._emit(
                progress, total_units, total_units, "Terminé — fichier temporaire supprimé."
            )
        log(
            f"Benchmark terminé : {len(self.results)} mesure(s), "
            f"annulé={'oui' if self.cancelled else 'non'}."
        )
        return self.results
