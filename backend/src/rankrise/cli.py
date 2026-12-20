"""`rankrise` console script."""

import argparse
import asyncio
import sys
from collections.abc import Callable, Sequence

import structlog
from pydantic import ValidationError

from rankrise import bootstrap
from rankrise.platform.config import Settings, describe_errors, get_settings
from rankrise.platform.logging import configure_logging

log = structlog.get_logger(__name__)

Handler = Callable[[Settings], int]


def bot(settings: Settings) -> int:
    asyncio.run(bootstrap.run_bot(settings))
    return 0


def migrate(settings: Settings) -> int:
    bootstrap.run_migrations(settings)
    log.info("migrate.done")
    return 0


def healthcheck(settings: Settings) -> int:
    try:
        asyncio.run(bootstrap.healthcheck(settings))
    except Exception as exc:
        log.error("healthcheck.failed", error=str(exc))
        return 1
    return 0


COMMANDS: dict[str, tuple[Handler, str]] = {
    "bot": (bot, "run the Telegram bot (long polling)"),
    "migrate": (migrate, "upgrade the database schema"),
    "healthcheck": (healthcheck, "exit 0 only if the database answers"),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rankrise", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (handler, help_text) in COMMANDS.items():
        commands.add_parser(name, help=help_text).set_defaults(handler=handler)
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = get_settings()
    except ValidationError as exc:
        # Logging needs settings, so this one goes to stderr as plain text.
        print(f"rankrise: invalid configuration: {describe_errors(exc)}", file=sys.stderr)
        return 2
    configure_logging(settings, process=args.command)
    handler: Handler = args.handler
    try:
        return handler(settings)
    except bootstrap.ConfigurationError as exc:
        log.error("config.error", error=str(exc))
        return 2


def main() -> None:
    sys.exit(run())
