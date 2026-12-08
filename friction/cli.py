"""Command-line entry points for ``friction``."""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .analyze import analyze_events
from .model import DEFAULT_LOG_PATH, EventLogError, load_events
from .report import render_json, render_markdown
from .runner import DEFAULT_TAIL_BYTES, execute


def _non_negative_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return parsed


def _positive_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError(
            "must be a finite number greater than zero"
        )
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="friction",
        description=(
            "Passively record command friction and turn event logs into "
            "deterministic reports."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    run_parser = subparsers.add_parser(
        "run",
        help="run a command and append one event",
        description=(
            "Run a command without a shell, stream its output, and append an "
            "event with exit code, duration, and bounded output tails."
        ),
    )
    run_parser.add_argument(
        "--log",
        default=str(DEFAULT_LOG_PATH),
        metavar="PATH",
        help=f"event log to append to (default: {DEFAULT_LOG_PATH})",
    )
    run_parser.add_argument(
        "--session",
        default=None,
        metavar="NAME",
        help="session label; defaults to $FRICTION_SESSION or 'default'",
    )
    run_parser.add_argument(
        "--tail-bytes",
        type=_non_negative_int,
        default=DEFAULT_TAIL_BYTES,
        metavar="N",
        help=f"maximum bytes stored per output stream (default: {DEFAULT_TAIL_BYTES})",
    )
    run_parser.add_argument(
        "--timeout",
        type=_positive_float,
        default=None,
        metavar="SECONDS",
        help="kill the direct child after this many seconds",
    )
    run_parser.add_argument(
        "--no-redact",
        action="store_true",
        help="store signatures and output tails without redaction",
    )
    run_parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        metavar="COMMAND",
        help="command and arguments; place them after --",
    )

    report_parser = subparsers.add_parser(
        "report",
        help="analyze an event log",
        description="Analyze a JSONL event log and print a stable report.",
    )
    report_parser.add_argument(
        "--in",
        dest="input_path",
        default=str(DEFAULT_LOG_PATH),
        metavar="PATH",
        help=f"event log to read (default: {DEFAULT_LOG_PATH})",
    )
    report_parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="output format (default: markdown)",
    )
    report_parser.add_argument(
        "--no-redact",
        action="store_true",
        help="do not redact data loaded from the event log",
    )
    return parser


def _write_stdout(text: str) -> None:
    """Write report bytes as UTF-8 with LF newlines on every platform."""

    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        buffer.write(text.encode("utf-8"))
        buffer.flush()
    else:
        sys.stdout.write(text)
        sys.stdout.flush()


def _run(args: argparse.Namespace) -> int:
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print(
            "friction run: error: no command given (use -- before the command)",
            file=sys.stderr,
        )
        return 2

    session = args.session
    if session is None:
        session = os.environ.get("FRICTION_SESSION") or "default"
    if not session.strip():
        print("friction run: error: session name must not be empty", file=sys.stderr)
        return 2

    try:
        result = execute(
            command,
            args.log,
            session=session,
            tail_bytes=args.tail_bytes,
            timeout=args.timeout,
            do_redact=not args.no_redact,
        )
    except (OSError, ValueError) as exc:
        print(f"friction run: error: {exc}", file=sys.stderr)
        return 2
    return result.exit_code


def _report(args: argparse.Namespace) -> int:
    try:
        events, bad_lines = load_events(Path(args.input_path))
    except EventLogError as exc:
        print(f"friction: {exc}", file=sys.stderr)
        return 2

    analysis = analyze_events(
        events, bad_lines=bad_lines, redact=not args.no_redact
    )
    output = (
        render_json(analysis)
        if args.format == "json"
        else render_markdown(analysis)
    )
    try:
        _write_stdout(output)
    except BrokenPipeError:
        return 0
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse ``argv`` (default: ``sys.argv[1:]``) and dispatch a subcommand."""

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.subcommand == "run":
        return _run(args)
    return _report(args)
