"""Tests for stable Markdown and JSON report rendering."""

# secret-scan: file-ignore - synthetic credentials used to test redaction
from __future__ import annotations

import json

from friction.analyze import analyze_events
from friction.model import Event
from friction.report import render_json, render_markdown


def make_event(
    *,
    signature: str = "cmd",
    exit_code: int = 0,
    duration_ms: int = 100,
    ts: str = "2026-01-01T00:00:00.000Z",
    session: str = "s",
    stderr: str = "",
    stdout: str = "",
) -> Event:
    return Event(
        ts=ts,
        session=session,
        signature=signature,
        argv=(signature,),
        exit_code=exit_code,
        duration_ms=duration_ms,
        stdout_tail=stdout,
        stderr_tail=stderr,
    )


def test_markdown_has_all_sections() -> None:
    events = [
        make_event(exit_code=1, signature="pytest -q", stderr="AssertionError"),
        make_event(exit_code=1, signature="pytest -q", stderr="AssertionError"),
        make_event(exit_code=0, signature="pytest -q"),
        make_event(exit_code=1, signature="sudo deploy", stderr="Permission denied"),
    ]
    markdown = render_markdown(analyze_events(events))
    for heading in (
        "# Agent Friction Report",
        "## Repeat failure clusters",
        "## Flaky commands",
        "## Retry storms",
        "## Slow outliers",
        "## Environment failures",
    ):
        assert heading in markdown
    assert "`pytest -q`" in markdown
    assert "permission denied" in markdown
    assert markdown.endswith("\n")


def test_empty_report_is_explicit() -> None:
    markdown = render_markdown(analyze_events([]))
    assert "_No repeated failures detected._" in markdown
    assert "_No commands both succeeded and failed._" in markdown
    assert "_No retry storms detected._" in markdown
    assert "_No slow outliers detected._" in markdown
    assert "_No environment-class failures detected._" in markdown

    payload = json.loads(render_json(analyze_events([])))
    assert payload["summary"]["events"] == 0
    assert payload["findings"]["repeat_failures"] == []


def test_json_schema_and_determinism() -> None:
    events = [
        make_event(exit_code=1, signature="pytest -q"),
        make_event(exit_code=1, signature="pytest -q"),
    ]
    analysis = analyze_events(events)
    first = render_json(analysis)
    second = render_json(analysis)
    assert first == second
    payload = json.loads(first)
    assert payload["schema_version"] == 1
    assert payload["summary"]["events"] == 2
    assert payload["findings"]["repeat_failures"][0]["failures"] == 2


def test_markdown_is_stable() -> None:
    events = [
        make_event(exit_code=1, signature="b"),
        make_event(exit_code=1, signature="b"),
        make_event(exit_code=1, signature="a"),
        make_event(exit_code=1, signature="a"),
    ]
    analysis = analyze_events(events)
    assert render_markdown(analysis) == render_markdown(analysis)


def test_table_pipes_are_escaped() -> None:
    events = [
        make_event(exit_code=1, signature="tool | pipe"),
        make_event(exit_code=1, signature="tool | pipe"),
    ]
    markdown = render_markdown(analyze_events(events))
    assert "tool \\| pipe" in markdown


def test_markdown_escapes_html_and_strips_terminal_escapes() -> None:
    events = [
        make_event(
            exit_code=1,
            signature="tool\x1b[31mred",
            session="<b>bold</b>",
        ),
        make_event(
            exit_code=1,
            signature="tool\x1b[31mred",
            session="<b>bold</b>",
        ),
    ]
    markdown = render_markdown(analyze_events(events))
    assert "&lt;b&gt;bold&lt;/b&gt;" in markdown
    assert "| <b>bold</b> |" not in markdown
    assert "\x1b" not in markdown
    assert "[31m" not in markdown


def test_report_redacts_loaded_samples() -> None:
    events = [
        make_event(
            exit_code=1,
            signature="deploy",
            stderr="Permission denied\nAPI_KEY=superSecret123",
        )
    ]
    analysis = analyze_events(events)
    markdown = render_markdown(analysis)
    payload = render_json(analysis)
    assert "superSecret123" not in markdown
    assert "superSecret123" not in payload
    assert "[REDACTED]" in markdown


def test_ratio_and_duration_formatting() -> None:
    events = [
        make_event(duration_ms=100),
        make_event(duration_ms=100),
        make_event(duration_ms=100),
        make_event(duration_ms=1000, signature="slow"),
    ]
    markdown = render_markdown(analyze_events(events))
    assert "1.00 s" in markdown
    assert "10.00x" in markdown
    assert "100 ms" in markdown
