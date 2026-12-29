from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jun.core.logging import (
    configure_logging,
    get_logger,
    sanitize_log_text,
    shutdown_logging,
)


class LoggingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        shutdown_logging()

    def tearDown(self) -> None:
        shutdown_logging()
        self.temporary.cleanup()

    def test_sanitizes_common_credentials(self) -> None:
        samples = {
            "password=hunter2": "hunter2",
            '"api_key": "abc123"': "abc123",
            "token: xyz789": "xyz789",
            "Authorization: Bearer secret-token": "secret-token",
            "Bearer standalone-token": "standalone-token",
        }
        for message, secret in samples.items():
            with self.subTest(message=message):
                sanitized = sanitize_log_text(message)
                self.assertNotIn(secret, sanitized)
                self.assertIn("<redacted>", sanitized)

    def test_writes_rotating_log_with_redaction(self) -> None:
        logger = configure_logging(self.root, console=False)
        get_logger("tests").info("startup password=hunter2")
        for handler in logger.handlers:
            handler.flush()
        content = (self.root / "jun.log").read_text(encoding="utf-8")
        self.assertIn("startup", content)
        self.assertIn("<redacted>", content)
        self.assertNotIn("hunter2", content)

    def test_reconfiguration_does_not_duplicate_handlers(self) -> None:
        first = configure_logging(self.root, console=False)
        second = configure_logging(self.root, console=False)
        self.assertIs(first, second)
        self.assertEqual(len(second.handlers), 1)
        second.info("one-message")
        for handler in second.handlers:
            handler.flush()
        content = (self.root / "jun.log").read_text(encoding="utf-8")
        self.assertEqual(content.count("one-message"), 1)

    def test_logger_hierarchy_and_invalid_level(self) -> None:
        self.assertEqual(get_logger("core").name, "jun.core")
        self.assertEqual(get_logger("jun.core").name, "jun.core")
        with self.assertRaises(ValueError):
            configure_logging(console=False, level="NOT_A_LEVEL")


if __name__ == "__main__":
    unittest.main()
