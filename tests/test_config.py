from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from jun.core.config import AppConfig, ConfigError, load_config, save_config


class ConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_defaults_derive_local_paths(self) -> None:
        config = AppConfig(data_dir=self.root / "data", allowed_roots=(self.root,))
        self.assertEqual(config.database_path, self.root / "data" / "jun.sqlite3")
        self.assertEqual(config.log_dir, self.root / "data" / "logs")
        self.assertEqual(config.model, "qwen2.5:1.5b")

    def test_json_and_environment_overrides(self) -> None:
        path = self.root / "settings.json"
        path.write_text(
            json.dumps({"model": "from-file", "request_timeout": 10, "data_dir": str(self.root / "json-data")}),
            encoding="utf-8",
        )
        config = load_config(
            path,
            env={
                "JUN_MODEL": "from-environment",
                "JUN_MAX_HISTORY_MESSAGES": "7",
                "JUN_ALLOWED_ROOTS": str(self.root),
            },
        )
        self.assertEqual(config.model, "from-environment")
        self.assertEqual(config.request_timeout, 10.0)
        self.assertEqual(config.max_history_messages, 7)
        self.assertEqual(config.allowed_roots, (self.root.resolve(),))

    def test_save_and_reload_preserves_settings(self) -> None:
        config = AppConfig(data_dir=self.root / "data", allowed_roots=(self.root,))
        path = save_config(config, self.root / "saved.json")
        loaded = load_config(path, env={})
        self.assertEqual(loaded.to_dict(), config.to_dict())

    def test_invalid_values_are_rejected(self) -> None:
        with self.assertRaises(ConfigError):
            AppConfig(ollama_host="not-a-url", data_dir=self.root, allowed_roots=(self.root,))
        with self.assertRaises(ConfigError):
            AppConfig(ollama_host="http://user:password@localhost:11434", data_dir=self.root, allowed_roots=(self.root,))
        with self.assertRaises(ConfigError):
            AppConfig(request_timeout=0, data_dir=self.root, allowed_roots=(self.root,))
        with self.assertRaises(ConfigError):
            AppConfig(max_history_messages=1.5, data_dir=self.root, allowed_roots=(self.root,))
        with self.assertRaises(ConfigError):
            AppConfig(data_dir=self.root, allowed_roots=())

    def test_unknown_and_credential_fields_are_rejected(self) -> None:
        with self.assertRaises(ConfigError):
            AppConfig.from_dict({"moodel": "typo"})
        with self.assertRaises(ConfigError):
            AppConfig.from_dict({"api_key": "not-allowed"})

    def test_missing_file_has_actionable_error(self) -> None:
        with self.assertRaises(ConfigError):
            load_config(self.root / "missing.json", env={})


if __name__ == "__main__":
    unittest.main()
