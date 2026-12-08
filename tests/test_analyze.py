"""Tests for the five deterministic friction rules."""

# secret-scan: file-ignore - synthetic credentials used to test redaction
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from friction.analyze import analyze_events
from friction.model import Event

BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)


def make_event(
    offset_ms: int = 0,
    *,
    signature: str = "cmd",
    exit_code: int = 0,
    duration_ms: int = 100,
    session: str = "s",
    stderr: str = "",
    stdout: str = "",
    timed_out: bool = False,
) -> Event:
    ts = (BASE + timedelta(milliseconds=offset_ms)).isoformat(
        timespec="milliseconds"
    )
    return Event(
        ts=ts.replace("+00:00", "Z"),
        session=session,
        signature=signature,
        argv=(signature,),
        exit_code=exit_code,
        duration_ms=duration_ms,
        timed_out=timed_out,
        stdout_tail=stdout,
        stderr_tail=stderr,
    )


def test_empty_event_list() -> None:
    analysis = analyze_events([])
    assert analysis["summary"]["events"] == 0
    assert analysis["summary"]["sessions"] == []
    assert analysis["summary"]["total_duration_ms"] == 0
    for rows in analysis["findings"].values():
        assert rows == []


def test_repeat_failures_and_flaky_commands() -> None:
    events = [
        make_event(0, signature="alpha", exit_code=1),
        make_event(1, signature="alpha", exit_code=1),
        make_event(2, signature="alpha", exit_code=0),
        make_event(3, signature="beta", exit_code=1),
        make_event(4, signature="beta", exit_code=1),
        make_event(5, signature="gamma", exit_code=0),
        make_event(6, signature="gamma", exit_code=1),
    ]
    analysis = analyze_events(events)
    repeat = analysis["findings"]["repeat_failures"]
    assert [row["signature"] for row in repeat] == ["alpha", "beta"]
    assert repeat[0]["failures"] == 2
    assert repeat[0]["exit_codes"] == [1]
    flaky = analysis["findings"]["flaky_commands"]
    assert [row["signature"] for row in flaky] == ["alpha", "gamma"]
    assert flaky[0]["successes"] == 1
    assert flaky[0]["failures"] == 2


def test_retry_storm_includes_exact_window_boundary() -> None:
    events = [
        make_event(0, signature="retry", exit_code=1),
        make_event(30_000, signature="retry", exit_code=1),
        make_event(60_000, signature="retry", exit_code=0),
    ]
    storms = analyze_events(events)["findings"]["retry_storms"]
    assert len(storms) == 1
    assert storms[0]["attempts"] == 3
    assert storms[0]["failures"] == 2
    assert storms[0]["span_ms"] == 60_000


def test_retry_storm_breaks_above_window() -> None:
    events = [
        make_event(0, signature="retry", exit_code=1),
        make_event(30_000, signature="retry", exit_code=1),
        make_event(90_001, signature="retry", exit_code=1),
    ]
    assert analyze_events(events)["findings"]["retry_storms"] == []


def test_retry_storm_requires_consecutive_signatures() -> None:
    events = [
        make_event(0, signature="same"),
        make_event(10_000, signature="other"),
        make_event(20_000, signature="same"),
        make_event(30_000, signature="same"),
    ]
    assert analyze_events(events)["findings"]["retry_storms"] == []


def test_slow_outliers_are_scoped_per_session() -> None:
    events = [
        make_event(0, signature="fast", duration_ms=100, session="a"),
        make_event(1, signature="fast", duration_ms=100, session="a"),
        make_event(2, signature="fast", duration_ms=100, session="a"),
        make_event(3, signature="slow", duration_ms=1000, session="a"),
        make_event(4, signature="steady", duration_ms=1000, session="b"),
        make_event(5, signature="steady", duration_ms=1000, session="b"),
        make_event(6, signature="steady", duration_ms=1000, session="b"),
        make_event(7, signature="steady", duration_ms=1000, session="b"),
    ]
    slow = analyze_events(events)["findings"]["slow_outliers"]
    assert len(slow) == 1
    assert slow[0]["signature"] == "slow"
    assert slow[0]["session"] == "a"
    assert slow[0]["median_ms"] == 100
    assert slow[0]["ratio"] == 10.0


def test_slow_outliers_skip_zero_median() -> None:
    events = [
        make_event(0, signature="instant", duration_ms=0),
        make_event(1, signature="instant", duration_ms=0),
        make_event(2, signature="slow", duration_ms=5000),
    ]
    assert analyze_events(events)["findings"]["slow_outliers"] == []


def test_environment_failure_classification() -> None:
    events = [
        make_event(0, signature="sleep <n>", exit_code=124, timed_out=True),
        make_event(
            1, signature="pnpm install", exit_code=127, stderr="command not found"
        ),
        make_event(
            2,
            signature="sudo deploy",
            exit_code=1,
            stderr="boom\nsudo: Permission denied",
        ),
        make_event(
            3,
            signature="pytest -q",
            exit_code=1,
            stderr="AssertionError: 1 != 2",
        ),
    ]
    rows = analyze_events(events)["findings"]["environment_failures"]
    assert [(row["category"], row["signature"]) for row in rows] == [
        ("timeout", "sleep <n>"),
        ("command_not_found", "pnpm install"),
        ("permission_denied", "sudo deploy"),
    ]
    assert rows[2]["sample_message"] == "sudo: Permission denied"


def test_environment_classification_ignores_successes() -> None:
    events = [
        make_event(0, signature="curl", exit_code=0, stderr="permission denied")
    ]
    assert analyze_events(events)["findings"]["environment_failures"] == []


def test_analysis_redacts_signatures_and_samples_by_default() -> None:
    events = [
        make_event(
            0,
            signature="deploy --token=fakeSecret12345",
            exit_code=1,
            stderr="Permission denied\nAuthorization: Bearer fakeBearer1234",
        )
    ]
    redacted = analyze_events(events)
    environment = redacted["findings"]["environment_failures"][0]
    assert "fakeSecret12345" not in environment["signature"]
    assert environment["sample_message"] == "Authorization: [REDACTED]"
    assert "fakeBearer1234" not in str(redacted)

    raw = analyze_events(events, redact=False)
    assert "fakeSecret12345" in raw["findings"]["environment_failures"][0]["signature"]
    assert "fakeBearer1234" in raw["findings"]["environment_failures"][0][
        "sample_message"
    ]


def test_analysis_summary_counts() -> None:
    events = [
        make_event(0, exit_code=0, duration_ms=10, timed_out=False),
        make_event(1, exit_code=1, duration_ms=20, timed_out=True),
        make_event(2, exit_code=2, duration_ms=30, timed_out=False, session="x"),
    ]
    summary = analyze_events(events, bad_lines=2)["summary"]
    assert summary == {
        "events": 3,
        "bad_lines": 2,
        "sessions": ["s", "x"],
        "sessions_count": 2,
        "successes": 1,
        "failures": 2,
        "timeouts": 1,
        "total_duration_ms": 60,
    }
