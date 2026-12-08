"""End-to-end tests for the command-line interface."""

# secret-scan: file-ignore - synthetic credentials used to test redaction
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_event_log(path):
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def test_version(cli) -> None:
    result = cli("--version")
    assert result.returncode == 0
    assert "friction 1.0.0" in result.stdout


def test_run_streams_output_and_writes_event(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = "import sys; print('hello-out'); print('hello-err', file=sys.stderr)"
    result = cli("run", "--log", log, "--", sys.executable, "-c", code)
    assert result.returncode == 0
    assert "hello-out" in result.stdout
    assert "hello-err" in result.stderr
    events = read_event_log(log)
    assert len(events) == 1
    assert events[0]["exit_code"] == 0
    assert events[0]["session"] == "default"


def test_run_failure_uses_child_exit_code(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    result = cli(
        "run", "--log", log, "--", sys.executable, "-c", "raise SystemExit(3)"
    )
    assert result.returncode == 3
    events = read_event_log(log)
    assert events[0]["exit_code"] == 3


def test_run_timeout_returns_124(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = "import time; time.sleep(10)"
    result = cli(
        "run", "--log", log, "--timeout", "0.2", "--", sys.executable, "-c", code
    )
    assert result.returncode == 124
    events = read_event_log(log)
    assert events[0]["timed_out"] is True
    assert events[0]["exit_code"] == 124


def test_run_missing_command_records_event(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    result = cli("run", "--log", log, "--", "friction-no-such-command-xyz")
    assert result.returncode == 127
    assert "command not found" in result.stderr
    events = read_event_log(log)
    assert events[0]["exit_code"] == 127


def test_run_without_command_is_usage_error(cli, tmp_path) -> None:
    result = cli("run", "--log", tmp_path / "events.jsonl")
    assert result.returncode == 2
    assert "no command given" in result.stderr


def test_run_empty_command_is_usage_error(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    result = cli("run", "--log", log, "--", "")
    assert result.returncode == 2
    assert "must not be empty" in result.stderr
    assert not log.exists()


def test_run_rejects_non_finite_timeout(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    for value in ("inf", "-inf", "nan"):
        result = cli(
            "run",
            "--log",
            log,
            f"--timeout={value}",
            "--",
            sys.executable,
            "-c",
            "print('x')",
        )
        assert result.returncode == 2
        assert "finite" in result.stderr
    assert not log.exists()


def test_session_flag_and_environment(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    result = cli(
        "run",
        "--log",
        log,
        "--session",
        "agent-7",
        "--",
        sys.executable,
        "-c",
        "print('x')",
    )
    assert result.returncode == 0
    assert read_event_log(log)[0]["session"] == "agent-7"

    env = os.environ.copy()
    env["FRICTION_SESSION"] = "from-env"
    result = cli(
        "run",
        "--log",
        log,
        "--",
        sys.executable,
        "-c",
        "print('x')",
        env=env,
    )
    assert result.returncode == 0
    assert read_event_log(log)[1]["session"] == "from-env"


def test_default_log_path(cli, tmp_path) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "friction",
            "run",
            "--",
            sys.executable,
            "-c",
            "print('default path')",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert result.returncode == 0
    log = tmp_path / ".friction" / "events.jsonl"
    assert log.is_file()
    assert read_event_log(log)[0]["exit_code"] == 0


def test_redaction_end_to_end(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = (
        "import sys; "
        "print('Authorization: Bearer fakeBearerToken12345'); "
        "print('API_KEY=fakeApiKey123456', file=sys.stderr); "
        "raise SystemExit(1)"
    )
    for _ in range(2):
        result = cli("run", "--log", log, "--", sys.executable, "-c", code)
        assert result.returncode == 1
    stored = log.read_text(encoding="utf-8")
    assert "fakeBearerToken12345" not in stored
    assert "fakeApiKey123456" not in stored
    assert "[REDACTED]" in stored

    report = cli("report", "--in", log, "--format", "json")
    assert report.returncode == 0
    payload = json.loads(report.stdout)
    assert "fakeBearerToken12345" not in report.stdout
    assert "fakeApiKey123456" not in report.stdout
    assert "[REDACTED]" in report.stdout
    assert payload["summary"]["events"] == 2
    assert payload["findings"]["repeat_failures"][0]["failures"] == 2


def test_no_redact_end_to_end(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    code = (
        "import sys; print('API_KEY=fakeApiKey123456', file=sys.stderr); "
        "raise SystemExit(1)"
    )
    for _ in range(2):
        result = cli(
            "run", "--log", log, "--no-redact", "--", sys.executable, "-c", code
        )
        assert result.returncode == 1
    assert "fakeApiKey123456" in log.read_text(encoding="utf-8")

    redacted_report = cli("report", "--in", log)
    assert "fakeApiKey123456" not in redacted_report.stdout

    report = cli("report", "--in", log, "--format", "json", "--no-redact")
    assert report.returncode == 0
    assert "fakeApiKey123456" in report.stdout


def test_report_counts_bad_lines(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    cli("run", "--log", log, "--", sys.executable, "-c", "print('ok')")
    with log.open("a", encoding="utf-8") as handle:
        handle.write("not json\n\n")
    result = cli("report", "--in", log, "--format", "json")
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["summary"]["events"] == 1
    assert payload["summary"]["bad_lines"] == 1


def test_report_empty_log(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    log.write_text("", encoding="utf-8")
    result = cli("report", "--in", log, "--format", "json")
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["summary"]["events"] == 0
    assert payload["summary"]["bad_lines"] == 0

    markdown = cli("report", "--in", log)
    assert markdown.returncode == 0
    assert "_No repeated failures detected._" in markdown.stdout


def test_report_skips_hostile_but_schema_valid_lines(cli, tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    cli("run", "--log", log, "--", sys.executable, "-c", "print('ok')")
    payload = read_event_log(log)[0]
    huge = dict(payload, duration_ms=2**40)
    surrogate = dict(payload, session="\ud800")
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(huge) + "\n")
        handle.write(json.dumps(surrogate) + "\n")
    result = cli("report", "--in", log, "--format", "json")
    assert result.returncode == 0
    summary = json.loads(result.stdout)["summary"]
    assert summary["events"] == 1
    assert summary["bad_lines"] == 2


def test_report_missing_log_is_explicit(cli, tmp_path) -> None:
    result = cli("report", "--in", tmp_path / "missing.jsonl")
    assert result.returncode == 2
    assert "not found" in result.stderr


def test_report_rejects_directory(cli, tmp_path) -> None:
    result = cli("report", "--in", tmp_path)
    assert result.returncode == 2
    assert "directory" in result.stderr


def test_demo_report_matches_expected_and_is_stable(cli) -> None:
    first = cli("report", "--in", ROOT / "demo" / "events.jsonl")
    second = cli("report", "--in", ROOT / "demo" / "events.jsonl")
    assert first.returncode == 0
    assert second.returncode == 0
    assert first.stdout == second.stdout
    expected = (ROOT / "demo" / "expected-report.md").read_text(encoding="utf-8")
    assert first.stdout == expected

    raw_markdown = subprocess.run(
        [
            sys.executable,
            "-m",
            "friction",
            "report",
            "--in",
            str(ROOT / "demo" / "events.jsonl"),
        ],
        cwd=ROOT,
        capture_output=True,
        timeout=60,
    )
    assert raw_markdown.stdout == (ROOT / "demo" / "expected-report.md").read_bytes()

    first_json = cli(
        "report", "--in", ROOT / "demo" / "events.jsonl", "--format", "json"
    )
    second_json = cli(
        "report", "--in", ROOT / "demo" / "events.jsonl", "--format", "json"
    )
    assert first_json.stdout == second_json.stdout
    expected_json = (ROOT / "demo" / "expected-report.json").read_text(
        encoding="utf-8"
    )
    assert first_json.stdout == expected_json
    raw_json = subprocess.run(
        [
            sys.executable,
            "-m",
            "friction",
            "report",
            "--in",
            str(ROOT / "demo" / "events.jsonl"),
            "--format",
            "json",
        ],
        cwd=ROOT,
        capture_output=True,
        timeout=60,
    )
    assert raw_json.stdout == (ROOT / "demo" / "expected-report.json").read_bytes()
    payload = json.loads(first_json.stdout)
    assert payload["summary"]["events"] == 19
    assert payload["findings"]["repeat_failures"][0]["signature"] == (
        "curl -s http://localhost:8000/health"
    )
    assert any(
        row["signature"] == "pytest tests/test_api.py"
        for row in payload["findings"]["slow_outliers"]
    )
    assert any(
        row["signature"] == "pytest -q"
        for row in payload["findings"]["flaky_commands"]
    )


def test_demo_contains_preembedded_friction(cli) -> None:
    result = cli(
        "report", "--in", ROOT / "demo" / "events.jsonl", "--format", "json"
    )
    payload = json.loads(result.stdout)
    assert len(payload["findings"]["repeat_failures"]) >= 1
    assert len(payload["findings"]["flaky_commands"]) >= 1
    assert len(payload["findings"]["slow_outliers"]) >= 1
