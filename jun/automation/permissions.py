"""Safety boundaries for JUN's computer automation tools."""

from __future__ import annotations

import os
import shlex
from collections.abc import Callable, Collection, Iterable
from pathlib import Path

from jun.core.config import AppConfig

Confirmation = Callable[[str], bool]


class PermissionDeniedError(PermissionError):
    """Raised when an operation crosses a JUN safety boundary."""


class PermissionManager:
    """Authorize paths and sensitive operations for a configured set of roots."""

    def __init__(self, allowed_roots: Iterable[str | Path]) -> None:
        roots = tuple(Path(root).expanduser().resolve() for root in allowed_roots)
        if not roots:
            raise ValueError("at least one allowed root is required")
        self.allowed_roots = roots

    @classmethod
    def from_config(cls, config: AppConfig) -> "PermissionManager":
        return cls(config.allowed_roots)

    def authorize_path(self, path: str | os.PathLike[str], *, purpose: str = "file access") -> Path:
        """Resolve a path and ensure it remains below an allowed root.

        Resolution follows existing symlinks, preventing a symlink inside an
        allowed directory from escaping that boundary.
        """

        candidate = Path(path).expanduser().resolve()
        for root in self.allowed_roots:
            try:
                candidate.relative_to(root)
            except ValueError:
                continue
            return candidate
        raise PermissionDeniedError(f"{purpose} is outside the allowed JUN roots: {candidate}")

    def authorize_destructive(self, action: str, confirmation: Confirmation | None = None) -> str:
        """Require an explicit affirmative callback for a destructive action."""

        if not isinstance(action, str) or not action.strip():
            raise ValueError("action must be non-empty text")
        if confirmation is None or not confirmation(action.strip()):
            raise PermissionDeniedError(f"confirmation required for: {action.strip()}")
        return action.strip()

    @staticmethod
    def authorize_command(command: str, *, allowed_executables: Collection[str]) -> list[str]:
        """Validate a command against an explicit executable allowlist.

        Shell control operators are rejected; this method never invokes a shell.
        The returned argument list is suitable for ``subprocess`` with
        ``shell=False`` after the caller performs any application-specific checks.
        """

        if not isinstance(command, str) or not command.strip():
            raise ValueError("command must be non-empty text")
        if any(operator in command for operator in (";", "&&", "||", "|", "`", "$(")):
            raise PermissionDeniedError("shell control operators are not allowed")
        try:
            parts = shlex.split(command, posix=os.name != "nt")
        except ValueError as exc:
            raise PermissionDeniedError("command could not be parsed safely") from exc
        if not parts:
            raise PermissionDeniedError("command is empty")
        executable = Path(parts[0]).name.lower()
        allowed = {Path(item).name.lower() for item in allowed_executables}
        if executable not in allowed:
            raise PermissionDeniedError(f"executable is not allowlisted: {parts[0]}")
        return parts
