"""Safe file operations confined by the JUN permission layer."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable, Collection, Iterable
from pathlib import Path

from jun.automation.permissions import PermissionDeniedError, PermissionManager
from jun.core.config import AppConfig

Confirmation = Callable[[str], bool]


class FileManager:
    """Perform non-shell file operations inside authorized roots."""

    def __init__(self, permissions: PermissionManager) -> None:
        self.permissions = permissions

    @classmethod
    def from_config(cls, config: AppConfig) -> "FileManager":
        return cls(PermissionManager.from_config(config))

    def create_folder(self, path: str | os.PathLike[str]) -> Path:
        destination = self.permissions.authorize_path(path, purpose="folder creation")
        if destination.exists():
            if not destination.is_dir():
                raise FileExistsError(f"a file already exists at {destination}")
            return destination
        destination.mkdir(parents=True, exist_ok=False)
        return destination

    def create_document(
        self,
        path: str | os.PathLike[str],
        content: str,
        *,
        overwrite: bool = False,
        confirmation: Confirmation | None = None,
    ) -> Path:
        """Create a UTF-8 document, atomically replacing only after confirmation."""

        if not isinstance(content, str):
            raise TypeError("document content must be text")
        destination = self.permissions.authorize_path(path, purpose="document creation")
        destination.parent.mkdir(parents=True, exist_ok=True)
        self.permissions.authorize_path(destination.parent, purpose="document parent")
        if destination.exists():
            if not destination.is_file():
                raise FileExistsError(f"not a regular file: {destination}")
            if not overwrite:
                raise FileExistsError(f"refusing to overwrite without overwrite=True: {destination}")
            self.permissions.authorize_destructive(f"overwrite {destination}", confirmation)
        temporary_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=destination.parent, prefix=".jun-write-", delete=False
            ) as handle:
                temporary_name = handle.name
                handle.write(content)
            os.replace(temporary_name, destination)
        finally:
            if temporary_name is not None and os.path.exists(temporary_name):
                os.unlink(temporary_name)
        return destination

    def read_file(self, path: str | os.PathLike[str], *, max_bytes: int = 1_000_000) -> str:
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
            raise ValueError("max_bytes must be a positive integer")
        source = self.permissions.authorize_path(path, purpose="file reading")
        if not source.is_file():
            raise FileNotFoundError(f"not a regular file: {source}")
        if source.stat().st_size > max_bytes:
            raise ValueError(f"file exceeds the {max_bytes}-byte reading limit")
        try:
            return source.read_bytes().decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("file is not valid UTF-8 text") from exc

    def search_files(
        self,
        query: str,
        *,
        root: str | os.PathLike[str] | None = None,
        extensions: Collection[str] | None = None,
        max_results: int = 100,
    ) -> list[Path]:
        """Find filenames containing ``query`` without following directory symlinks."""

        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be non-empty text")
        if isinstance(max_results, bool) or not isinstance(max_results, int) or not 1 <= max_results <= 1000:
            raise ValueError("max_results must be an integer between 1 and 1000")
        query = query.strip().casefold()
        normalized_extensions = {
            extension.casefold() if extension.startswith(".") else f".{extension.casefold()}"
            for extension in (extensions or ())
        }
        roots = (
            [self.permissions.authorize_path(root, purpose="file search")]
            if root is not None
            else list(self.permissions.allowed_roots)
        )
        results: list[Path] = []
        for search_root in roots:
            if not search_root.is_dir():
                continue
            for directory, dirnames, filenames in os.walk(search_root, followlinks=False):
                dirnames[:] = [
                    name for name in dirnames
                    if not (Path(directory) / name).is_symlink()
                ]
                for filename in filenames:
                    if query not in filename.casefold():
                        continue
                    candidate = Path(directory) / filename
                    if normalized_extensions and candidate.suffix.casefold() not in normalized_extensions:
                        continue
                    try:
                        authorized = self.permissions.authorize_path(candidate, purpose="file search result")
                    except PermissionDeniedError:
                        continue
                    results.append(authorized)
                    if len(results) >= max_results:
                        return sorted(results)
        return sorted(results)

    def delete_file(self, path: str | os.PathLike[str], *, confirmation: Confirmation | None = None) -> bool:
        source = self.permissions.authorize_path(path, purpose="file deletion")
        if not source.exists():
            return False
        if not source.is_file():
            raise PermissionDeniedError("only regular files can be deleted by this tool")
        self.permissions.authorize_destructive(f"delete {source}", confirmation)
        source.unlink()
        return True
