"""`rankrise` console script."""

import argparse
import asyncio
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from rankrise import bootstrap
from rankrise.platform.config import describe_errors, get_settings
from rankrise.platform.logging import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rankrise", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("bot", help="run the Telegram bot (long polling)")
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
    asyncio.run(bootstrap.run_bot(settings))  # `bot` is the only command so far
    return 0


def main() -> None:
    sys.exit(run())
