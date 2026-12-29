from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jun.automation.system_monitor import SystemMonitor


class FakeProcess:
    def __init__(self, pid: int, name: str, memory: float) -> None:
        self.info = {
            "pid": pid,
            "name": name,
            "cpu_percent": 1.0,
            "memory_percent": memory,
        }


class FakePsutil:
    def virtual_memory(self):
        return SimpleNamespace(percent=42.0, used=50, total=100)

    def disk_usage(self, path: str):
        return SimpleNamespace(percent=25.0, used=25, total=100)

    def cpu_percent(self, interval=None):
        return 12.5

    def process_iter(self, attributes):
        if attributes == ["pid"]:
            return iter([object(), object()])
        return iter([FakeProcess(1, "one", 10.0), FakeProcess(2, "two", 20.0)])


class SystemMonitorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_psutil_snapshot_and_process_limit(self) -> None:
        snapshot = SystemMonitor(self.root, psutil_module=FakePsutil()).snapshot(
            include_processes=True, top_processes=1
        )
        self.assertEqual(snapshot.cpu_percent, 12.5)
        self.assertEqual(snapshot.memory_percent, 42.0)
        self.assertEqual(snapshot.disk_percent, 25.0)
        self.assertEqual(snapshot.process_count, 2)
        self.assertEqual(len(snapshot.processes), 1)
        self.assertEqual(snapshot.processes[0].name, "two")
        self.assertEqual(snapshot.to_dict()["processes"][0]["pid"], 2)

    def test_fallback_disk_percentage(self) -> None:
        monitor = SystemMonitor(self.root, psutil_module=False)
        with (
            patch("jun.automation.system_monitor.shutil.disk_usage", return_value=SimpleNamespace(total=200, used=50)),
            patch.object(monitor, "_fallback_memory", return_value=(50.0, 50, 100)),
        ):
            snapshot = monitor.snapshot()
        self.assertEqual(snapshot.disk_percent, 25.0)
        self.assertEqual(snapshot.disk_used_bytes, 50)
        self.assertEqual(snapshot.memory_total_bytes, 100)

    def test_invalid_process_limit(self) -> None:
        with self.assertRaises(ValueError):
            SystemMonitor(self.root, psutil_module=FakePsutil()).snapshot(top_processes=51)


if __name__ == "__main__":
    unittest.main()
