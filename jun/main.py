"""Command-line entry point for JUN.

The desktop interface is added in a later development part. This entry point
provides real startup checks and terminal conversations through the local model.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from jun import APP_NAME, NEPALI_NAME, TAGLINE, __version__
from jun.core.application import bootstrap
from jun.core.assistant import Assistant
from jun.core.config import ConfigError
from jun.core.terminal import run_terminal_chat


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jun",
        description=f"{APP_NAME} ({NEPALI_NAME}) — {TAGLINE}",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="Validate configuration and verify JUN application startup.",
    )
    mode.add_argument(
        "--chat",
        action="store_true",
        help="Start an interactive terminal conversation with the local model.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.check:
        context = None
        try:
            context = bootstrap(console=False, file_logging=False)
        except (ConfigError, OSError, ValueError) as exc:
            print(f"{APP_NAME} startup failed: {exc}", file=sys.stderr)
            return 1
        finally:
            if context is not None:
                context.close()
        print(f"{APP_NAME} ({NEPALI_NAME}) {__version__}: startup OK")
        return 0
    if args.chat:
        context = None
        try:
            context = bootstrap(console=False)
            return run_terminal_chat(Assistant.from_config(context.config))
        except (ConfigError, OSError, ValueError) as exc:
            print(f"{APP_NAME} startup failed: {exc}", file=sys.stderr)
            return 1
        finally:
            if context is not None:
                context.close()
    build_parser().print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through the module CLI
    raise SystemExit(main())
