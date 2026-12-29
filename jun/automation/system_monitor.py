"""Lightweight local system resource snapshots for JUN."""

from __future__ import annotations

import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ProcessInfo:
    pid: int
    name: str
    cpu_percent: float | None
    memory_percent: float | None


@dataclass(frozen=True)
class SystemSnapshot:
    cpu_percent: float | None
    memory_percent: float | None
    memory_used_bytes: int | None
    memory_total_bytes: int | None
    disk_percent: float
    disk_used_bytes: int
    disk_total_bytes: int
    process_count: int | None
    processes: tuple[ProcessInfo, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "cpu_percent": self.cpu_percent,
            "memory_percent": self.memory_percent,
            "memory_used_bytes": self.memory_used_bytes,
            "memory_total_bytes": self.memory_total_bytes,
            "disk_percent": self.disk_percent,
            "disk_used_bytes": self.disk_used_bytes,
            "disk_total_bytes": self.disk_total_bytes,
            "process_count": self.process_count,
            "processes": [
                {
                    "pid": process.pid,
                    "name": process.name,
                    "cpu_percent": process.cpu_percent,
                    "memory_percent": process.memory_percent,
                }
                for process in self.processes
            ],
        }


class SystemMonitor:
    """Collect resource metrics without requiring a GPU or paid service."""

    def __init__(self, disk_path: str | Path | None = None, *, psutil_module: Any = None) -> None:
        self.disk_path = Path(disk_path or Path.home()).expanduser().resolve()
        if psutil_module is False:
            self._psutil = None
        else:
            if psutil_module is None:
                try:
                    import psutil as psutil_module
                except ImportError:
                    psutil_module = None
            self._psutil = psutil_module
        self._last_cpu_times = os.times() if hasattr(os, "times") else None
        self._last_cpu_sample = time.monotonic()

    def _fallback_cpu_percent(self) -> float | None:
        if self._last_cpu_times is None or not hasattr(os, "times"):
            return None
        current = os.times()
        now = time.monotonic()
        elapsed = now - self._last_cpu_sample
        previous = self._last_cpu_times
        self._last_cpu_times = current
        self._last_cpu_sample = now
        if elapsed <= 0:
            return None
        previous_cpu = previous.user + previous.system
        current_cpu = current.user + current.system
        return max(0.0, (current_cpu - previous_cpu) / elapsed * 100.0)

    @staticmethod
    def _linux_memory() -> tuple[float | None, int | None, int | None]:
        path = Path("/proc/meminfo")
        if not path.is_file():
            return None, None, None
        values: dict[str, int] = {}
        try:
            for line in path.read_text(encoding="ascii").splitlines():
                key, value = line.split(":", 1)
                values[key] = int(value.strip().split()[0]) * 1024
            total = values["MemTotal"]
            available = values.get("MemAvailable", values.get("MemFree", 0))
        except (OSError, ValueError, KeyError, IndexError):
            return None, None, None
        used = max(0, total - available)
        return (used / total * 100.0 if total else None), used, total

    @staticmethod
    def _windows_memory() -> tuple[float | None, int | None, int | None]:
        if os.name != "nt":
            return None, None, None
        import ctypes
        from ctypes import wintypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", wintypes.DWORD),
                ("memory_load", wintypes.DWORD),
                ("total_phys", ctypes.c_size_t),
                ("avail_phys", ctypes.c_size_t),
                ("total_page_file", ctypes.c_size_t),
                ("avail_page_file", ctypes.c_size_t),
                ("total_virtual", ctypes.c_size_t),
                ("avail_virtual", ctypes.c_size_t),
                ("avail_extended_virtual", ctypes.c_size_t),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        try:
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None, None, None
        except (AttributeError, OSError):
            return None, None, None
        total = int(status.total_phys)
        available = int(status.avail_phys)
        used = max(0, total - available)
        return (used / total * 100.0 if total else None), used, total

    def _fallback_memory(self) -> tuple[float | None, int | None, int | None]:
        if os.name == "nt":
            return self._windows_memory()
        linux = self._linux_memory()
        if linux[2] is not None:
            return linux
        try:
            total = int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
        except (OSError, ValueError, AttributeError):
            return None, None, None
        return None, None, total

    def snapshot(self, *, include_processes: bool = False, top_processes: int = 5) -> SystemSnapshot:
        if isinstance(top_processes, bool) or not isinstance(top_processes, int) or not 0 <= top_processes <= 50:
            raise ValueError("top_processes must be an integer between 0 and 50")
        if self._psutil is not None:
            memory = self._psutil.virtual_memory()
            disk = self._psutil.disk_usage(str(self.disk_path))
            processes: list[ProcessInfo] = []
            process_count: int | None = None
            if include_processes and top_processes:
                all_processes = list(self._psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]))
                process_count = len(all_processes)
                for process in all_processes:
                    try:
                        info = process.info
                    except Exception:
                        # Processes can disappear between iteration and inspection.
                        continue
                    processes.append(
                        ProcessInfo(
                            pid=int(info["pid"]),
                            name=str(info.get("name") or ""),
                            cpu_percent=info.get("cpu_percent"),
                            memory_percent=info.get("memory_percent"),
                        )
                    )
                processes.sort(
                    key=lambda process: (process.memory_percent or 0.0, process.cpu_percent or 0.0),
                    reverse=True,
                )
                processes = processes[:top_processes]
            else:
                process_count = sum(1 for _ in self._psutil.process_iter(["pid"]))
            return SystemSnapshot(
                cpu_percent=float(self._psutil.cpu_percent(interval=None)),
                memory_percent=float(memory.percent),
                memory_used_bytes=int(memory.used),
                memory_total_bytes=int(memory.total),
                disk_percent=float(disk.percent),
                disk_used_bytes=int(disk.used),
                disk_total_bytes=int(disk.total),
                process_count=process_count,
                processes=tuple(processes),
            )

        memory_percent, memory_used, memory_total = self._fallback_memory()
        disk = shutil.disk_usage(str(self.disk_path))
        process_count = None
        if Path("/proc").is_dir():
            try:
                process_count = sum(1 for name in os.listdir("/proc") if name.isdigit())
            except OSError:
                process_count = None
        return SystemSnapshot(
            cpu_percent=self._fallback_cpu_percent(),
            memory_percent=memory_percent,
            memory_used_bytes=memory_used,
            memory_total_bytes=memory_total,
            disk_percent=float(disk.used / disk.total * 100.0) if disk.total else 0.0,
            disk_used_bytes=int(disk.used),
            disk_total_bytes=int(disk.total),
            process_count=process_count,
        )
