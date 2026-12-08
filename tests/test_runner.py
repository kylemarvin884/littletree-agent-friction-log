"""Tests for streaming execution, bounds, timeouts, and exit codes."""

# secret-scan: file-ignore - synthetic credentials used to test redaction
from __future__ import annotations

import io
import os
import signal
import sys

import pytest

from friction.model import load_events
from friction.runner import execute


def run_to_bytes(argv, log, **kwargs):
    stdout = io.BytesIO()
    stderr = io.BytesIO()
    result = execute(argv, log, stdout=stdout, stderr=stderr, **kwargs)
    return result, stdout.getvalue(), stderr.getvalue()


def test_success_streams_output_and_records_event(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = (
        "import sys; print('out-line'); print('err-line', file=sys.stderr)"
    )
    result, stdout, stderr = run_to_bytes(
        [sys.executable, "-c", code], log, session="test"
    )
    assert result.exit_code == 0
    assert b"out-line" in stdout
    assert b"err-line" in stderr
    events, bad_lines = load_events(log)
    assert bad_lines == 0
    assert len(events) == 1
    event = events[0]
    assert event.session == "test"
    assert event.exit_code == 0
    assert event.timed_out is False
    assert "out-line" in event.stdout_tail
    assert "err-line" in event.stderr_tail
    assert event.stdout_bytes == len(stdout)
    assert event.stderr_bytes == len(stderr)
    assert event.signature.startswith(os.path.basename(sys.executable))


def test_failure_exit_code_is_preserved(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    result, _, _ = run_to_bytes(
        [sys.executable, "-c", "raise SystemExit(3)"], log
    )
    assert result.exit_code == 3
    events, _ = load_events(log)
    assert events[0].exit_code == 3


def test_missing_command_records_environment_event(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    result, _, stderr = run_to_bytes(
        ["friction-command-that-does-not-exist-xyz"], log
    )
    assert result.exit_code == 127
    assert b"command not found" in stderr
    events, _ = load_events(log)
    assert len(events) == 1
    assert events[0].exit_code == 127
    assert "command not found" in events[0].stderr_tail


def test_timeout_kills_child_and_records_flag(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = "import time; time.sleep(10)"
    result, _, _ = run_to_bytes(
        [sys.executable, "-c", code], log, timeout=0.2
    )
    assert result.exit_code == 124
    events, _ = load_events(log)
    event = events[0]
    assert event.timed_out is True
    assert event.exit_code == 124
    assert event.duration_ms >= 150


def test_output_tails_are_bounded(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = "import sys; sys.stdout.write('x' * 10000)"
    result, stdout, _ = run_to_bytes(
        [sys.executable, "-c", code], log, tail_bytes=100
    )
    assert result.exit_code == 0
    assert len(stdout) == 10000
    events, _ = load_events(log)
    event = events[0]
    assert len(event.stdout_tail) == 100
    assert event.stdout_bytes == 10000
    assert event.stdout_tail == "x" * 100


def test_zero_tail_bytes_keeps_lengths_only(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    result, stdout, _ = run_to_bytes(
        [sys.executable, "-c", "print('hello')"], log, tail_bytes=0
    )
    assert result.exit_code == 0
    assert stdout.rstrip() == b"hello"
    events, _ = load_events(log)
    assert events[0].stdout_tail == ""
    assert events[0].stdout_bytes == len(stdout)


def test_redaction_is_applied_before_storage(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = (
        "import sys; "
        "print('Authorization: Bearer fakeBearerToken12345'); "
        "print('API_KEY=fakeApiKey123456', file=sys.stderr)"
    )
    result, _, _ = run_to_bytes([sys.executable, "-c", code], log)
    assert result.exit_code == 0
    stored = log.read_text(encoding="utf-8")
    assert "fakeBearerToken12345" not in stored
    assert "fakeApiKey123456" not in stored
    assert "[REDACTED]" in stored
    events, _ = load_events(log)
    assert events[0].redacted is True


def test_no_redact_keeps_original_text(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = "import sys; print('API_KEY=fakeApiKey123456', file=sys.stderr)"
    result, _, _ = run_to_bytes(
        [sys.executable, "-c", code], log, do_redact=False
    )
    assert result.exit_code == 0
    stored = log.read_text(encoding="utf-8")
    assert "fakeApiKey123456" in stored
    events, _ = load_events(log)
    assert events[0].redacted is False


def test_invalid_arguments_are_rejected(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    with pytest.raises(ValueError):
        execute([], log)
    with pytest.raises(ValueError):
        execute([sys.executable, "--version"], log, tail_bytes=-1)
    with pytest.raises(ValueError):
        execute([sys.executable, "--version"], log, timeout=0)


def test_non_finite_timeout_is_rejected(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    for value in (float("inf"), float("-inf"), float("nan")):
        with pytest.raises(ValueError):
            execute([sys.executable, "-c", "pass"], log, timeout=value)
    assert not log.exists()


def test_empty_command_is_rejected(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    with pytest.raises(ValueError):
        execute([""], log)
    assert not log.exists()


def test_spawn_failure_diagnostic_is_reported_once(tmp_path) -> None:
    _, _, stderr = run_to_bytes(
        ["friction-command-that-does-not-exist-xyz"], tmp_path / "events.jsonl"
    )
    assert stderr.count(b"command not found") == 1


def test_unwritable_log_does_not_change_exit_code(tmp_path, capsys) -> None:
    log = tmp_path / "log-directory"
    log.mkdir()
    result, stdout, _ = run_to_bytes(
        [sys.executable, "-c", "print('still runs')"], log
    )
    assert result.exit_code == 0
    assert b"still runs" in stdout
    assert "could not write event log" in capsys.readouterr().err


@pytest.mark.skipif(os.name == "nt", reason="POSIX signal semantics")
def test_signal_termination_is_normalized(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"
    result, _, _ = run_to_bytes([sys.executable, "-c", code], log)
    assert result.exit_code == 128 + signal.SIGTERM
    events, _ = load_events(log)
    assert events[0].signal == signal.SIGTERM
    assert events[0].exit_code == 128 + signal.SIGTERM
