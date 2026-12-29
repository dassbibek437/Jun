from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jun.automation.permissions import PermissionDeniedError, PermissionManager
from jun.core.config import AppConfig


class PermissionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)
        self.root = self.base / "allowed"
        self.root.mkdir()
        self.outside = self.base / "outside"
        self.outside.mkdir()
        self.manager = PermissionManager([self.root])

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_path_boundaries(self) -> None:
        candidate = self.manager.authorize_path(self.root / "new" / "file.txt")
        self.assertEqual(candidate, (self.root / "new" / "file.txt").resolve())
        with self.assertRaises(PermissionDeniedError):
            self.manager.authorize_path(self.outside / "file.txt")

    def test_symlink_cannot_escape_root(self) -> None:
        link = self.root / "escape"
        try:
            link.symlink_to(self.outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not available")
        with self.assertRaises(PermissionDeniedError):
            self.manager.authorize_path(link / "file.txt")

    def test_destructive_confirmation_is_mandatory(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.manager.authorize_destructive("delete file")
        with self.assertRaises(PermissionDeniedError):
            self.manager.authorize_destructive("delete file", lambda action: False)
        self.assertEqual(
            self.manager.authorize_destructive("delete file", lambda action: True), "delete file"
        )

    def test_command_allowlist_and_operator_rejection(self) -> None:
        self.assertEqual(
            self.manager.authorize_command("python script.py", allowed_executables={"python"}),
            ["python", "script.py"],
        )
        with self.assertRaises(PermissionDeniedError):
            self.manager.authorize_command("rm file.txt", allowed_executables={"python"})
        for command in ("python x; rm x", "python x && rm x", "python x | rm x", "python `rm x`", "python $(rm x)"):
            with self.subTest(command=command), self.assertRaises(PermissionDeniedError):
                self.manager.authorize_command(command, allowed_executables={"python"})

    def test_config_factory(self) -> None:
        config = AppConfig(data_dir=self.base / "data", allowed_roots=(self.root,))
        manager = PermissionManager.from_config(config)
        self.assertEqual(manager.allowed_roots, (self.root.resolve(),))


if __name__ == "__main__":
    unittest.main()
