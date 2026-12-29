"""Allowlisted application and website launching without unrestricted shell access."""

from __future__ import annotations

import os
import subprocess
import webbrowser
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jun.automation.permissions import PermissionDeniedError, PermissionManager

Runner = Callable[[Sequence[str]], Any]
BrowserOpener = Callable[[str], Any]


def _default_applications() -> dict[str, str]:
    if os.name == "nt":
        return {
            "chrome": "chrome.exe",
            "edge": "msedge.exe",
            "vscode": "code.exe",
            "notepad": "notepad.exe",
            "explorer": "explorer.exe",
        }
    return {
        "chrome": "google-chrome",
        "edge": "microsoft-edge",
        "vscode": "code",
        "notepad": "notepad",
        "explorer": "explorer",
    }


class ApplicationLauncher:
    """Launch only configured application aliases and validated web URLs."""

    def __init__(
        self,
        applications: Mapping[str, str] | None = None,
        *,
        runner: Runner | None = None,
        browser_opener: BrowserOpener | None = None,
    ) -> None:
        selected_applications = applications if applications is not None else _default_applications()
        self.applications = {
            name.casefold(): executable for name, executable in selected_applications.items()
        }
        if not self.applications:
            raise ValueError("at least one application alias is required")
        self._runner = runner or self._spawn
        self._browser_opener = browser_opener or webbrowser.open

    @staticmethod
    def _spawn(arguments: Sequence[str]) -> Any:
        return subprocess.Popen(list(arguments), shell=False)

    @property
    def available_applications(self) -> dict[str, str]:
        return dict(self.applications)

    def launch_application(
        self, name: str, *, arguments: Collection[str] = ()
    ) -> Any:
        if not isinstance(name, str) or name.casefold() not in self.applications:
            raise ValueError(f"unknown application alias: {name!r}")
        executable = self.applications[name.casefold()]
        if not isinstance(executable, str) or not executable.strip():
            raise ValueError("configured executable must be non-empty text")
        if isinstance(arguments, (str, bytes)) or any(
            not isinstance(argument, str) or "\x00" in argument for argument in arguments
        ):
            raise ValueError("application arguments must be a collection of text without NUL characters")
        parts = [executable, *arguments]
        command_line = subprocess.list2cmdline(parts)
        PermissionManager.authorize_command(
            command_line, allowed_executables={Path(executable).name}
        )
        # Preserve the original vector: Windows command-line reparsing can
        # otherwise retain quotes as literal argument characters.
        return self._runner(parts)

    def open_website(self, url: str) -> bool:
        """Open an HTTP(S) URL in the user's browser after strict validation."""

        if not isinstance(url, str) or not url.strip():
            raise ValueError("url must be non-empty text")
        if any(character.isspace() for character in url):
            raise PermissionDeniedError("website URLs must not contain whitespace")
        parsed = urlparse(url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise PermissionDeniedError("only absolute HTTP(S) websites can be opened")
        if parsed.username is not None or parsed.password is not None:
            raise PermissionDeniedError("website URLs must not contain embedded credentials")
        return bool(self._browser_opener(url.strip()))
