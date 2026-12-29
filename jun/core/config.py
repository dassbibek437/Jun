"""Validated local configuration for JUN.

Configuration is deliberately limited to non-secret application settings. API
keys, passwords, and tokens are not accepted as configuration values.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse


class ConfigError(ValueError):
    """Raised when a JUN configuration value is invalid."""


def default_data_dir() -> Path:
    """Return a per-user data directory without creating it."""

    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "JUN"
    return Path.home() / ".jun"


def default_allowed_roots() -> tuple[Path, ...]:
    """Return the conservative default root for user-authorized file tools."""

    return (Path.home() / "JUN",)


def _path(value: Any, name: str) -> Path:
    if not isinstance(value, (str, os.PathLike)) or not str(value).strip():
        raise ConfigError(f"{name} must be a non-empty path")
    return Path(value).expanduser().resolve()


def _positive_number(value: Any, name: str, *, integer: bool = False) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ConfigError(f"{name} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} must be a number") from exc
    if not number > 0 or number == float("inf"):
        raise ConfigError(f"{name} must be greater than zero")
    if integer:
        if not number.is_integer():
            raise ConfigError(f"{name} must be an integer")
        return int(number)
    return number


@dataclass
class AppConfig:
    """Application settings loaded from disk and the environment.

    Paths are resolved when the object is constructed. ``database_path`` and
    ``log_dir`` default to locations below ``data_dir``.
    """

    data_dir: Path = field(default_factory=default_data_dir)
    database_path: Path | None = None
    log_dir: Path | None = None
    ollama_host: str = "http://127.0.0.1:11434"
    model: str = "qwen2.5:1.5b"
    request_timeout: float = 120.0
    max_history_messages: int = 20
    speech_language: str = "en"
    voice_model: str = "en_US-lessac-medium"
    allowed_roots: tuple[Path, ...] = field(default_factory=default_allowed_roots)

    def __post_init__(self) -> None:
        self.data_dir = _path(self.data_dir, "data_dir")
        self.database_path = (
            _path(self.database_path, "database_path")
            if self.database_path is not None
            else self.data_dir / "jun.sqlite3"
        )
        self.log_dir = _path(self.log_dir, "log_dir") if self.log_dir is not None else self.data_dir / "logs"
        if not isinstance(self.ollama_host, str) or not self.ollama_host.strip():
            raise ConfigError("ollama_host must be a non-empty URL")
        self.ollama_host = self.ollama_host.strip().rstrip("/")
        parsed = urlparse(self.ollama_host)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ConfigError("ollama_host must be an absolute http(s) URL")
        if parsed.username is not None or parsed.password is not None:
            raise ConfigError("ollama_host must not contain embedded credentials")
        if not isinstance(self.model, str) or not self.model.strip():
            raise ConfigError("model must be a non-empty string")
        self.model = self.model.strip()
        self.request_timeout = _positive_number(self.request_timeout, "request_timeout")
        self.max_history_messages = _positive_number(
            self.max_history_messages, "max_history_messages", integer=True
        )
        if not isinstance(self.speech_language, str) or not self.speech_language.strip():
            raise ConfigError("speech_language must be a non-empty language tag")
        self.speech_language = self.speech_language.strip()
        if not isinstance(self.voice_model, str) or not self.voice_model.strip():
            raise ConfigError("voice_model must be a non-empty string")
        self.voice_model = self.voice_model.strip()
        if not isinstance(self.allowed_roots, (list, tuple)):
            raise ConfigError("allowed_roots must be a list or tuple of paths")
        self.allowed_roots = tuple(_path(root, "allowed_roots") for root in self.allowed_roots)
        if not self.allowed_roots:
            raise ConfigError("at least one allowed root is required")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation without secrets."""

        values = asdict(self)
        values["data_dir"] = str(self.data_dir)
        values["database_path"] = str(self.database_path)
        values["log_dir"] = str(self.log_dir)
        values["allowed_roots"] = [str(root) for root in self.allowed_roots]
        return values

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> "AppConfig":
        """Build settings from a mapping, rejecting misspellings and secrets."""

        known = {item.name for item in fields(cls)}
        unknown = set(values) - known
        if unknown:
            raise ConfigError(f"unknown configuration field(s): {', '.join(sorted(unknown))}")
        forbidden = {
            key for key in values
            if any(word in key.lower() for word in ("password", "passwd", "token", "secret", "api_key", "apikey"))
        }
        if forbidden:
            raise ConfigError(f"credential-like configuration is not allowed: {', '.join(sorted(forbidden))}")
        normalized = dict(values)
        for key in ("data_dir", "database_path", "log_dir"):
            if key in normalized and normalized[key] is not None:
                normalized[key] = _path(normalized[key], key)
        if "allowed_roots" in normalized and isinstance(normalized["allowed_roots"], str):
            normalized["allowed_roots"] = [
                item for item in normalized["allowed_roots"].split(os.pathsep) if item
            ]
        return cls(**normalized)


# A concise alias is useful to callers and keeps the public API approachable.
Settings = AppConfig


def _environment_values(env: Mapping[str, str]) -> dict[str, Any]:
    mapping = {
        "JUN_DATA_DIR": "data_dir",
        "JUN_DATABASE_PATH": "database_path",
        "JUN_LOG_DIR": "log_dir",
        "JUN_OLLAMA_HOST": "ollama_host",
        "JUN_MODEL": "model",
        "JUN_REQUEST_TIMEOUT": "request_timeout",
        "JUN_MAX_HISTORY_MESSAGES": "max_history_messages",
        "JUN_SPEECH_LANGUAGE": "speech_language",
        "JUN_VOICE_MODEL": "voice_model",
        "JUN_ALLOWED_ROOTS": "allowed_roots",
    }
    values: dict[str, Any] = {}
    for variable, key in mapping.items():
        if variable in env and env[variable] != "":
            values[key] = env[variable]
    return values


def load_config(
    path: str | os.PathLike[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
) -> AppConfig:
    """Load JSON settings, then apply environment overrides.

    If ``path`` is omitted, ``JUN_CONFIG`` is honored when set. Otherwise the
    optional ``config/settings.json`` file is used when it exists.
    """

    environment = os.environ if env is None else env
    selected = path or environment.get("JUN_CONFIG")
    if selected is None:
        candidate = Path("config/settings.json")
        selected = candidate if candidate.is_file() else None
    values: dict[str, Any] = {}
    if selected is not None:
        config_path = Path(selected).expanduser()
        if not config_path.is_file():
            raise ConfigError(f"configuration file does not exist: {config_path}")
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"could not read configuration file: {config_path}") from exc
        if not isinstance(loaded, dict):
            raise ConfigError("configuration file must contain a JSON object")
        values.update(loaded)
    values.update(_environment_values(environment))
    return AppConfig.from_dict(values)


def save_config(config: AppConfig, path: str | os.PathLike[str]) -> Path:
    """Atomically save non-secret settings to ``path``."""

    destination = Path(path).expanduser()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent, prefix=".jun-settings-", delete=False
        ) as handle:
            temporary_name = handle.name
            json.dump(config.to_dict(), handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        if os.name != "nt":
            os.chmod(temporary_name, 0o600)
        os.replace(temporary_name, destination)
    finally:
        if temporary_name is not None and os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return destination
