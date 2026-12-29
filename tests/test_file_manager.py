from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jun.automation.file_manager import FileManager
from jun.automation.permissions import PermissionDeniedError, PermissionManager


class FileManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)
        self.root = self.base / "root"
        self.root.mkdir()
        self.outside = self.base / "outside.txt"
        self.outside.write_text("outside", encoding="utf-8")
        self.files = FileManager(PermissionManager([self.root]))

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_create_read_and_search(self) -> None:
        folder = self.files.create_folder(self.root / "docs")
        path = self.files.create_document(folder / "note.txt", "hello")
        self.assertEqual(self.files.read_file(path), "hello")
        self.assertEqual(self.files.search_files("NOTE", extensions={"txt"}), [path.resolve()])
        self.assertEqual(self.files.search_files("note", extensions={".md"}), [])
        with self.assertRaises(PermissionDeniedError):
            self.files.read_file(self.outside)

    def test_overwrite_requires_flag_and_confirmation(self) -> None:
        path = self.files.create_document(self.root / "note.txt", "old")
        with self.assertRaises(FileExistsError):
            self.files.create_document(path, "new")
        with self.assertRaises(PermissionDeniedError):
            self.files.create_document(path, "new", overwrite=True)
        with self.assertRaises(PermissionDeniedError):
            self.files.create_document(path, "new", overwrite=True, confirmation=lambda action: False)
        self.files.create_document(path, "new", overwrite=True, confirmation=lambda action: True)
        self.assertEqual(self.files.read_file(path), "new")
        self.assertEqual(list(self.root.glob(".jun-write-*")), [])

    def test_delete_requires_confirmation(self) -> None:
        path = self.files.create_document(self.root / "note.txt", "hello")
        with self.assertRaises(PermissionDeniedError):
            self.files.delete_file(path)
        self.assertTrue(path.exists())
        self.assertTrue(self.files.delete_file(path, confirmation=lambda action: True))
        self.assertFalse(self.files.delete_file(path, confirmation=lambda action: True))

    def test_read_limits_and_invalid_utf8(self) -> None:
        path = self.files.create_document(self.root / "note.txt", "hello")
        with self.assertRaises(ValueError):
            self.files.read_file(path, max_bytes=2)
        binary = self.root / "binary.txt"
        binary.write_bytes(b"\xff\xfe")
        with self.assertRaises(ValueError):
            self.files.read_file(binary)


if __name__ == "__main__":
    unittest.main()
