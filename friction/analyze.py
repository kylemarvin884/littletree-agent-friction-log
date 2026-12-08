"""Deterministic analysis of recorded events.

All rules are pure functions of the event list: no clock, network, randomness
or mutable global state is involved.  Reports can therefore be compared byte
for byte across machines.
"""

from __future__ import annotations

import re
import statistics
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Iterable

from .model import Event, parse_ts
from .redact import redact_text

RETRY_WINDOW_MS = 60_000
SLOW_FACTOR = 3.0

ENVIRONMENT_CATEGORIES = ("timeout", "command_not_found", "permission_denied")
_CATEGORY_ORDER = {name: index for index, name in enumerate(ENVIRONMENT_CATEGORIES)}

_COMMAND_NOT_FOUND_RE = re.compile(
    r"command not found|"
    r"is not recognized as an internal or external command|"
    r"executable file not found|"
    r"no such file or directory: .*command",
    re.IGNORECASE,
)
_PERMISSION_RE = re.compile(
    r"permission denied|"
    r"access is denied|"
    r"operation not permitted|"
    r"\beacces\b|\beperm\b|"
    r"must be run as root|"
    r"are you root|"
    r"requires? root",
    re.IGNORECASE,
)
_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")

def _failure(event: Event) -> bool:
    return event.exit_code != 0


def _maybe_redact(text: str, redact: bool) -> str:
    return redact_text(text) if redact else text


def _maybe_redact_argv(argv: Iterable[str], redact: bool) -> list[str]:
    return [redact_text(item) for item in argv] if redact else list(argv)


def _clean_sample(text: str, redact: bool, limit: int = 200) -> str:
    """Reduce a tail to one readable line for the report."""

    if redact:
        text = redact_text(text)
    text = _ANSI_RE.sub("", text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    sample = " ".join(lines[-1].split())
    if len(sample) > limit:
        sample = sample[: limit - 3].rstrip() + "..."
    return sample


def _classify_environment(event: Event) -> str | None:
    if not _failure(event):
        return None
    if event.timed_out:
        return "timeout"
    text = f"{event.stderr_tail}\n{event.stdout_tail}"
    if event.exit_code in (127, 9009) or _COMMAND_NOT_FOUND_RE.search(text):
        return "command_not_found"
    if event.exit_code == 126 or _PERMISSION_RE.search(text):
        return "permission_denied"
    return None


def analyze_events(
    events: Iterable[Event], *, bad_lines: int = 0, redact: bool = True
) -> dict[str, Any]:
    """Compute the summary and five finding groups for ``events``.

    The result is JSON-ready and deterministically ordered.  ``redact`` applies
    the same redaction rules to signatures, sample argv and sample messages so
    that replaying an unredacted log cannot leak credentials into a report.
    """

    items = list(events)
    sessions = sorted({event.session for event in items})

    summary = {
        "events": len(items),
        "bad_lines": int(bad_lines),
        "sessions": sessions,
        "sessions_count": len(sessions),
        "successes": sum(1 for event in items if event.exit_code == 0),
        "failures": sum(1 for event in items if event.exit_code != 0),
        "timeouts": sum(1 for event in items if event.timed_out),
        "total_duration_ms": sum(event.duration_ms for event in items),
    }

    repeat_failures = _repeat_failures(items, redact)
    flaky_commands = _flaky_commands(items, redact)
    retry_storms = _retry_storms(items, redact)
    slow_outliers = _slow_outliers(items, redact)
    environment_failures = _environment_failures(items, redact)

    findings = {
        "repeat_failures": repeat_failures,
        "flaky_commands": flaky_commands,
        "retry_storms": retry_storms,
        "slow_outliers": slow_outliers,
        "environment_failures": environment_failures,
    }
    return {"summary": summary, "findings": findings}


def _repeat_failures(items: list[Event], redact: bool) -> list[dict[str, Any]]:
    grouped: dict[str, list[tuple[int, datetime, Event]]] = defaultdict(list)
    for index, event in enumerate(items):
        if _failure(event):
            grouped[event.signature].append((index, parse_ts(event.ts), event))

    rows: list[dict[str, Any]] = []
    for signature, group in grouped.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda item: (item[1], item[0]))
        first = group[0][2]
        last = group[-1][2]
        rows.append(
            {
                "signature": _maybe_redact(signature, redact),
                "failures": len(group),
                "sessions": sorted({event.session for _, _, event in group}),
                "exit_codes": sorted({event.exit_code for _, _, event in group}),
                "first_ts": first.ts,
                "last_ts": last.ts,
                "sample_argv": _maybe_redact_argv(first.argv, redact),
            }
        )
    rows.sort(key=lambda row: (-row["failures"], row["signature"]))
    return rows


def _flaky_commands(items: list[Event], redact: bool) -> list[dict[str, Any]]:
    grouped: dict[str, list[Event]] = defaultdict(list)
    for event in items:
        grouped[event.signature].append(event)

    rows: list[dict[str, Any]] = []
    for signature, group in grouped.items():
        successes = sum(1 for event in group if event.exit_code == 0)
        failures = len(group) - successes
        if successes == 0 or failures == 0:
            continue
        rows.append(
            {
                "signature": _maybe_redact(signature, redact),
                "successes": successes,
                "failures": failures,
                "invocations": len(group),
                "sessions": sorted({event.session for event in group}),
            }
        )
    rows.sort(
        key=lambda row: (-row["failures"], -row["successes"], row["signature"])
    )
    return rows


def _retry_storms(items: list[Event], redact: bool) -> list[dict[str, Any]]:
    by_session: dict[str, list[tuple[int, datetime, Event]]] = defaultdict(list)
    for index, event in enumerate(items):
        by_session[event.session].append((index, parse_ts(event.ts), event))

    rows: list[dict[str, Any]] = []
    for session in sorted(by_session):
        ordered = sorted(by_session[session], key=lambda item: (item[1], item[0]))
        index = 0
        while index < len(ordered):
            end = index + 1
            while end < len(ordered):
                previous = ordered[end - 1][1]
                current = ordered[end][1]
                if ordered[end][2].signature != ordered[index][2].signature:
                    break
                if current - previous > timedelta(milliseconds=RETRY_WINDOW_MS):
                    break
                end += 1
            if end - index >= 3:
                run = ordered[index:end]
                first = run[0][2]
                last = run[-1][2]
                rows.append(
                    {
                        "signature": _maybe_redact(first.signature, redact),
                        "session": session,
                        "attempts": len(run),
                        "failures": sum(
                            1 for _, _, event in run if _failure(event)
                        ),
                        "first_ts": first.ts,
                        "last_ts": last.ts,
                        "span_ms": max(
                            0,
                            int(
                                (
                                    run[-1][1] - run[0][1]
                                ).total_seconds()
                                * 1000
                            ),
                        ),
                        "exit_codes": sorted(
                            {event.exit_code for _, _, event in run}
                        ),
                        "sample_argv": _maybe_redact_argv(first.argv, redact),
                    }
                )
            index = end
    rows.sort(
        key=lambda row: (
            row["session"],
            parse_ts(row["first_ts"]),
            row["signature"],
        )
    )
    return rows


def _slow_outliers(items: list[Event], redact: bool) -> list[dict[str, Any]]:
    by_session: dict[str, list[Event]] = defaultdict(list)
    for event in items:
        by_session[event.session].append(event)

    rows: list[dict[str, Any]] = []
    for session in sorted(by_session):
        session_events = by_session[session]
        median = statistics.median(event.duration_ms for event in session_events)
        if median <= 0:
            continue
        for event in session_events:
            if event.duration_ms < SLOW_FACTOR * median:
                continue
            rows.append(
                {
                    "signature": _maybe_redact(event.signature, redact),
                    "session": session,
                    "ts": event.ts,
                    "duration_ms": event.duration_ms,
                    "median_ms": median,
                    "ratio": round(event.duration_ms / median, 2),
                    "exit_code": event.exit_code,
                    "sample_argv": _maybe_redact_argv(event.argv, redact),
                }
            )
    rows.sort(
        key=lambda row: (
            -row["duration_ms"],
            row["signature"],
            row["session"],
            row["ts"],
        )
    )
    return rows


def _environment_failures(
    items: list[Event], redact: bool
) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[Event]] = defaultdict(list)
    for event in items:
        category = _classify_environment(event)
        if category is not None:
            grouped[(category, event.signature)].append(event)

    rows: list[dict[str, Any]] = []
    for (category, signature), group in grouped.items():
        sample_source = group[0].stderr_tail or group[0].stdout_tail
        rows.append(
            {
                "category": category,
                "signature": _maybe_redact(signature, redact),
                "count": len(group),
                "sessions": sorted({event.session for event in group}),
                "exit_codes": sorted({event.exit_code for event in group}),
                "sample_message": _clean_sample(sample_source, redact),
                "sample_argv": _maybe_redact_argv(group[0].argv, redact),
            }
        )
    rows.sort(
        key=lambda row: (
            _CATEGORY_ORDER.get(row["category"], len(_CATEGORY_ORDER)),
            row["signature"],
        )
    )
    return rows
