"""Stable Markdown and JSON rendering of an analysis result."""

from __future__ import annotations

import json
import re
from typing import Any, Sequence

SCHEMA_VERSION = 1

CATEGORY_LABELS = {
    "timeout": "timeout",
    "command_not_found": "command not found",
    "permission_denied": "permission denied",
}

_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def _sanitize(value: Any) -> str:
    """Remove terminal escape sequences and control characters."""

    return _CONTROL_RE.sub("", _ANSI_RE.sub("", str(value)))


def _plain(value: Any) -> str:
    text = _sanitize(value).replace("\r", " ").replace("\n", " ")
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return text.replace("|", "\\|")


def _code(value: Any) -> str:
    """Render inline code safely inside a Markdown table cell."""

    text = (
        _sanitize(value).replace("\r", " ").replace("\n", " ").replace("|", "\\|")
    )
    if not text:
        return ""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    padding = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{padding}{text}{padding}{fence}"


def _format_ms(milliseconds: int | float) -> str:
    if milliseconds < 1000:
        return f"{int(round(milliseconds))} ms"
    return f"{milliseconds / 1000:.2f} s"


def _table(
    headers: Sequence[str], alignments: Sequence[str], rows: Sequence[Sequence[str]]
) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(alignments) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def render_markdown(analysis: dict[str, Any]) -> str:
    """Render a deterministic Markdown report."""

    summary = analysis["summary"]
    findings = analysis["findings"]
    session_text = ", ".join(_code(name) for name in summary["sessions"]) or "_none_"

    lines = [
        "# Agent Friction Report",
        "",
        f"- Valid events: {summary['events']}",
        f"- Bad lines skipped: {summary['bad_lines']}",
        f"- Sessions: {summary['sessions_count']} ({session_text})",
        f"- Successes: {summary['successes']}",
        f"- Failures: {summary['failures']}",
        f"- Timeouts: {summary['timeouts']}",
        f"- Total command duration: {_format_ms(summary['total_duration_ms'])}",
        "",
    ]

    lines.append("## Repeat failure clusters")
    lines.append("")
    repeat = findings["repeat_failures"]
    if repeat:
        rows = [
            [
                _code(row["signature"]),
                str(row["failures"]),
                ", ".join(str(code) for code in row["exit_codes"]),
                ", ".join(_plain(name) for name in row["sessions"]),
                _plain(row["first_ts"]),
                _plain(row["last_ts"]),
            ]
            for row in repeat
        ]
        lines.extend(
            _table(
                [
                    "Signature",
                    "Failures",
                    "Exit codes",
                    "Sessions",
                    "First seen",
                    "Last seen",
                ],
                ["---", "---:", "---", "---", "---", "---"],
                rows,
            )
        )
    else:
        lines.append("_No repeated failures detected._")
    lines.append("")

    lines.append("## Flaky commands")
    lines.append("")
    flaky = findings["flaky_commands"]
    if flaky:
        rows = [
            [
                _code(row["signature"]),
                str(row["successes"]),
                str(row["failures"]),
                str(row["invocations"]),
                ", ".join(_plain(name) for name in row["sessions"]),
            ]
            for row in flaky
        ]
        lines.extend(
            _table(
                ["Signature", "Successes", "Failures", "Invocations", "Sessions"],
                ["---", "---:", "---:", "---:", "---"],
                rows,
            )
        )
    else:
        lines.append("_No commands both succeeded and failed._")
    lines.append("")

    lines.append("## Retry storms")
    lines.append("")
    storms = findings["retry_storms"]
    if storms:
        rows = [
            [
                _code(row["signature"]),
                _plain(row["session"]),
                str(row["attempts"]),
                str(row["failures"]),
                _format_ms(row["span_ms"]),
                _plain(row["first_ts"]),
            ]
            for row in storms
        ]
        lines.extend(
            _table(
                [
                    "Signature",
                    "Session",
                    "Attempts",
                    "Failures",
                    "Span",
                    "First seen",
                ],
                ["---", "---", "---:", "---:", "---:", "---"],
                rows,
            )
        )
    else:
        lines.append("_No retry storms detected._")
    lines.append("")

    lines.append("## Slow outliers")
    lines.append("")
    slow = findings["slow_outliers"]
    if slow:
        rows = [
            [
                _code(row["signature"]),
                _plain(row["session"]),
                _format_ms(row["duration_ms"]),
                _format_ms(row["median_ms"]),
                f"{row['ratio']:.2f}x",
                str(row["exit_code"]),
            ]
            for row in slow
        ]
        lines.extend(
            _table(
                [
                    "Signature",
                    "Session",
                    "Duration",
                    "Session median",
                    "Ratio",
                    "Exit",
                ],
                ["---", "---", "---:", "---:", "---:", "---:"],
                rows,
            )
        )
    else:
        lines.append("_No slow outliers detected._")
    lines.append("")

    lines.append("## Environment failures")
    lines.append("")
    environment = findings["environment_failures"]
    if environment:
        rows = [
            [
                _plain(CATEGORY_LABELS.get(row["category"], row["category"])),
                _code(row["signature"]),
                str(row["count"]),
                ", ".join(_plain(name) for name in row["sessions"]),
                _code(row["sample_message"]) if row["sample_message"] else "-",
            ]
            for row in environment
        ]
        lines.extend(
            _table(
                ["Category", "Signature", "Count", "Sessions", "Sample"],
                ["---", "---", "---:", "---", "---"],
                rows,
            )
        )
    else:
        lines.append("_No environment-class failures detected._")
    lines.append("")

    return "\n".join(lines)


def render_json(analysis: dict[str, Any]) -> str:
    """Render a deterministic, sorted JSON report."""

    payload = {
        "schema_version": SCHEMA_VERSION,
        "summary": analysis["summary"],
        "findings": analysis["findings"],
    }
    return (
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    )
