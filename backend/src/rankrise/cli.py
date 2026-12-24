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

Handler = Callable[[Settings, argparse.Namespace], int]


def bot(settings: Settings, _: argparse.Namespace) -> int:
    asyncio.run(bootstrap.run_bot(settings))
    return 0


def worker(settings: Settings, _: argparse.Namespace) -> int:
    asyncio.run(bootstrap.run_worker(settings))
    return 0


def migrate(settings: Settings, _: argparse.Namespace) -> int:
    bootstrap.run_migrations(settings)
    log.info("migrate.done")
    return 0


def backup(settings: Settings, _: argparse.Namespace) -> int:
    try:
        bootstrap.back_up(settings)
    except bootstrap.ConfigurationError:
        raise
    except Exception as exc:
        log.error("backup.failed", error=str(exc))
        return 1
    return 0


def healthcheck(settings: Settings, _: argparse.Namespace) -> int:
    try:
        asyncio.run(bootstrap.healthcheck(settings))
    except Exception as exc:
        log.error("healthcheck.failed", error=str(exc))
        return 1
    return 0


def reapply_deletions(settings: Settings, args: argparse.Namespace) -> int:
    removed = asyncio.run(bootstrap.reapply_deletions(settings, args.newer_database))
    log.info("deletions.reapplied", players_removed=removed)
    return 0


def advance_day(settings: Settings, args: argparse.Namespace) -> int:
    now = asyncio.run(bootstrap.advance_dev_clock(settings, args.days))
    log.info("dev.advance_day", days=args.days, fake_now=now.isoformat())
    return 0


COMMANDS: dict[str, tuple[Handler, str]] = {
    "bot": (bot, "run the Telegram bot (long polling)"),
    "worker": (worker, "run background and periodic jobs"),
    "migrate": (migrate, "upgrade the database schema"),
    "backup": (backup, "upload a database backup to R2 now"),
    "healthcheck": (healthcheck, "exit 0 only if the database answers"),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rankrise", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (handler, help_text) in COMMANDS.items():
        commands.add_parser(name, help=help_text).set_defaults(handler=handler)
    reapply = commands.add_parser(
        "reapply-deletions", help="after restoring a backup, erase deleted players again"
    )
    reapply.add_argument(
        "--newer-database",
        metavar="NAME",
        help="replaced database on the same server, to copy its newer deletions from",
    )
    reapply.set_defaults(handler=reapply_deletions)
    dev = commands.add_parser("dev", help="development helpers (ENV=dev only)")
    dev_commands = dev.add_subparsers(dest="dev_command", required=True)
    advance = dev_commands.add_parser("advance-day", help="move the dev clock forward")
    advance.add_argument("--days", type=int, default=1, help="days to advance (default 1)")
    advance.set_defaults(handler=advance_day)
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
        return handler(settings, args)
    except bootstrap.ConfigurationError as exc:
        log.error("config.error", error=str(exc))
        return 2


def main() -> None:
    sys.exit(run())
