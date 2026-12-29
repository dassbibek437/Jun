"""Local, rotating logging with credential redaction for JUN."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_DEFAULT_LOGGER = "jun"
_SECRET_NAME = (
    r"(?:api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|token|password|passwd|secret)"
)
_SECRET_PATTERNS = (
    re.compile(r"(?i)(\bAuthorization\b[\"']?\s*[:=]\s*)(?:Bearer\s+)?[^\s,;\"']+"),
    re.compile(r"(?i)(\bBearer\s+)([A-Za-z0-9._~+/=-]+)"),
    re.compile(rf"(?i)(\b{_SECRET_NAME}\b[\"']?\s*[:=]\s*[\"']?)([^\s,\"'}};]+)"),
)


def sanitize_log_text(value: object) -> str:
    """Redact common credential forms before text reaches a log handler."""

    text = str(value)
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(r"\1<redacted>", text)
    return text


class JUNFormatter(logging.Formatter):
    """Format log records while redacting secrets in the final message."""

    def format(self, record: logging.LogRecord) -> str:
        return sanitize_log_text(super().format(record))


def _level_number(level: str | int) -> int:
    if isinstance(level, int) and not isinstance(level, bool):
        return level
    if isinstance(level, str):
        number = logging.getLevelName(level.upper())
        if isinstance(number, int):
            return number
    raise ValueError(f"unknown logging level: {level!r}")


def configure_logging(
    log_dir: str | Path | None = None,
    *,
    level: str | int = "INFO",
    console: bool = True,
    logger_name: str = _DEFAULT_LOGGER,
) -> logging.Logger:
    """Configure JUN's logger and optionally a rotating ``jun.log`` file.

    Reconfiguration replaces only JUN's own handlers, making repeated startup
    calls safe and preventing duplicate messages.
    """

    numeric_level = _level_number(level)
    logger = logging.getLogger(logger_name)
    logger.setLevel(numeric_level)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = JUNFormatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    if console:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(numeric_level)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    if log_dir is not None:
        directory = Path(log_dir).expanduser().resolve()
        directory.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            directory / "jun.log",
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
            delay=True,
        )
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    if not logger.handlers:
        logger.addHandler(logging.NullHandler())
    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a logger in JUN's hierarchy without configuring global logging."""

    if not name or name == _DEFAULT_LOGGER:
        return logging.getLogger(_DEFAULT_LOGGER)
    if name == _DEFAULT_LOGGER or name.startswith(f"{_DEFAULT_LOGGER}."):
        return logging.getLogger(name)
    return logging.getLogger(f"{_DEFAULT_LOGGER}.{name.strip('.')}")


def shutdown_logging(logger_name: str = _DEFAULT_LOGGER) -> None:
    """Close JUN-owned handlers, primarily for clean tests and shutdown."""

    logger = logging.getLogger(logger_name)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
