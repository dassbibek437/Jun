from __future__ import annotations

import unittest

from jun.automation.application_launcher import ApplicationLauncher
from jun.automation.permissions import PermissionDeniedError


class ApplicationLauncherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.process_calls: list[list[str]] = []
        self.browser_calls: list[str] = []
        self.launcher = ApplicationLauncher(
            {"editor": "editor"},
            runner=lambda arguments: self.process_calls.append(list(arguments)) or "process",
            browser_opener=lambda url: self.browser_calls.append(url) or True,
        )

    def test_alias_launch_preserves_arguments(self) -> None:
        result = self.launcher.launch_application("EDITOR", arguments=["file name.txt"])
        self.assertEqual(result, "process")
        self.assertEqual(self.process_calls, [["editor", "file name.txt"]])
        self.assertIn("editor", self.launcher.available_applications)

    def test_unknown_alias_and_unsafe_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.launcher.launch_application("unknown")
        with self.assertRaises(PermissionDeniedError):
            self.launcher.launch_application("editor", arguments=["x;rm"])
        with self.assertRaises(ValueError):
            self.launcher.launch_application("editor", arguments="not-a-collection")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            ApplicationLauncher({})

    def test_website_validation_and_browser_result(self) -> None:
        self.assertTrue(self.launcher.open_website("https://example.com/path"))
        self.assertEqual(self.browser_calls, ["https://example.com/path"])
        for url in ("javascript:alert(1)", "file:///etc/passwd", "https://user:pass@example.com", "https://example.com/a b"):
            with self.subTest(url=url), self.assertRaises(PermissionDeniedError):
                self.launcher.open_website(url)


if __name__ == "__main__":
    unittest.main()
