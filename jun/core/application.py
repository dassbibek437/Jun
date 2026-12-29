"""Application bootstrap and lifecycle context for JUN."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Mapping

from jun.core.config import AppConfig, load_config
from jun.core.logging import configure_logging, shutdown_logging


@dataclass
class ApplicationContext:
    """Resources shared by JUN's entry points."""

    config: AppConfig
    logger: logging.Logger

    def close(self) -> None:
        """Release JUN-owned logging handlers."""

        shutdown_logging(self.logger.name)


def bootstrap(
    config_path: str | os.PathLike[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    console: bool = True,
    file_logging: bool = True,
) -> ApplicationContext:
    """Load settings and initialize the application without loading a model.

    Model and UI startup are separate concerns. This function performs only
    configuration and logging initialization, so it is safe to use for checks.
    """

    config = load_config(config_path, env=env)
    if file_logging:
        config.data_dir.mkdir(parents=True, exist_ok=True)
        if config.log_dir is not None:
            config.log_dir.mkdir(parents=True, exist_ok=True)
    logger = configure_logging(
        config.log_dir if file_logging and config.log_dir is not None else None,
        console=console,
    )
    logger.info("JUN application context initialized")
    return ApplicationContext(config=config, logger=logger)
