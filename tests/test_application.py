from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jun.core.application import bootstrap
from jun.core.config import ConfigError
from jun.core.logging import shutdown_logging
from jun.main import main


class ApplicationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.data_dir = self.root / "data"
        self.log_dir = self.root / "logs"
        self.config_path = self.root / "settings.json"
        self.config_path.write_text(
            json.dumps(
                {
                    "data_dir": str(self.data_dir),
                    "log_dir": str(self.log_dir),
                    "allowed_roots": [str(self.root)],
                    "model": "test-model",
                }
            ),
            encoding="utf-8",
        )
        shutdown_logging()

    def tearDown(self) -> None:
        shutdown_logging()
        self.temporary.cleanup()

    def test_bootstrap_initializes_local_resources(self) -> None:
        context = bootstrap(self.config_path, env={}, console=False)
        try:
            self.assertEqual(context.config.model, "test-model")
            self.assertTrue(self.data_dir.is_dir())
            self.assertTrue(self.log_dir.is_dir())
            for handler in context.logger.handlers:
                handler.flush()
            self.assertTrue((self.log_dir / "jun.log").is_file())
        finally:
            context.close()

    def test_check_mode_does_not_create_runtime_directories(self) -> None:
        context = bootstrap(self.config_path, env={}, console=False, file_logging=False)
        try:
            self.assertFalse(self.data_dir.exists())
            self.assertFalse(self.log_dir.exists())
        finally:
            context.close()

    def test_bootstrap_rejects_missing_configuration(self) -> None:
        with self.assertRaises(ConfigError):
            bootstrap(self.root / "missing.json", env={}, console=False, file_logging=False)

    def test_cli_reports_bootstrap_failure(self) -> None:
        with patch("jun.main.bootstrap", side_effect=ConfigError("invalid test settings")):
            self.assertEqual(main(["--check"]), 1)


if __name__ == "__main__":
    unittest.main()
