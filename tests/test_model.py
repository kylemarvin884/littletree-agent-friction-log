"""Tests for event validation, normalization, and JSONL storage."""

from __future__ import annotations

import json
import os
import stat

import pytest

from friction.model import (
    Event,
    EventLogError,
    append_event,
    load_events,
    normalize_signature,
    parse_ts,
)


def sample_event() -> Event:
    return Event(
        ts="2026-12-08T10:00:00.000Z",
        session="test",
        signature="python -m pytest -q",
        argv=("python", "-m", "pytest", "-q"),
        exit_code=1,
        duration_ms=321,
        stdout_tail="output",
        stderr_tail="failure",
        stdout_bytes=6,
        stderr_bytes=7,
        redacted=True,
    )


def test_normalize_signature_masks_only_variable_tokens() -> None:
    signature = normalize_signature(
        [
            r"C:\Tools\Python\python.exe",
            "/home/user/task.py",
            "42",
            "2026-12-08T10:00:00Z",
            r"C:\repo\project\file.txt",
            r"%TEMP%\scratch",
            "tests/test_api.py",
            r"--config=C:\repo\project\config.toml",
            "--jobs=12",
        ]
    )
    assert signature == (
        "python.exe <path> <n> <ts> <path> <tmp> "
        "tests/test_api.py --config=<path> --jobs=<n>"
    )


def test_normalize_signature_masks_uuid_and_keeps_relative_paths() -> None:
    assert normalize_signature(
        ["node", "scripts/verify.mjs", "550e8400-e29b-41d4-a716-446655440000"]
    ) == "node scripts/verify.mjs <id>"


def test_normalize_signature_keeps_windows_switch_options() -> None:
    assert normalize_signature(
        [
            "msbuild",
            "/p:Configuration=Debug",
            "/p:Configuration=Release",
            "/p:Number=123",
        ]
    ) == (
        "msbuild /p:Configuration=Debug /p:Configuration=Release "
        "/p:Number=123"
    )


def test_normalize_signature_requires_argv() -> None:
    with pytest.raises(ValueError):
        normalize_signature([])
    with pytest.raises(ValueError):
        normalize_signature(["python", 1])  # type: ignore[list-item]


def test_event_roundtrip() -> None:
    event = sample_event()
    restored = Event.from_dict(event.to_dict())
    assert restored == event


def test_event_defaults_byte_counts_from_tails() -> None:
    event = Event.from_dict(
        {
            "v": 1,
            "ts": "2026-12-08T10:00:00Z",
            "session": "s",
            "signature": "cmd",
            "argv": ["cmd"],
            "exit_code": 0,
            "duration_ms": 1,
            "stdout_tail": "abc",
            "stderr_tail": "defg",
        }
    )
    assert event.stdout_bytes == 3
    assert event.stderr_bytes == 4
    assert event.timed_out is False
    assert event.signal is None


@pytest.mark.parametrize(
    "mutation",
    [
        {"v": 2},
        {"v": True},
        {"ts": "not-a-time"},
        {"ts": "2026-12-08"},
        {"session": ""},
        {"signature": ""},
        {"argv": []},
        {"argv": "cmd"},
        {"argv": ["cmd", 3]},
        {"exit_code": -1},
        {"exit_code": 2**32},
        {"duration_ms": -1},
        {"timed_out": "yes"},
        {"signal": 0},
        {"stdout_tail": 5},
        {"stdout_bytes": -1},
        {"redacted": "yes"},
    ],
)
def test_event_rejects_invalid_fields(mutation: dict) -> None:
    payload = sample_event().to_dict()
    payload.update(mutation)
    with pytest.raises(ValueError):
        Event.from_dict(payload)


def test_event_accepts_native_windows_exit_codes() -> None:
    payload = sample_event().to_dict()
    payload["exit_code"] = 9009
    assert Event.from_dict(payload).exit_code == 9009
    payload["exit_code"] = 3221225477
    assert Event.from_dict(payload).exit_code == 3221225477


def test_event_rejects_non_object() -> None:
    with pytest.raises(ValueError):
        Event.from_dict(["not", "an", "object"])


def test_event_rejects_unbounded_duration() -> None:
    payload = sample_event().to_dict()
    payload["duration_ms"] = 2**31
    with pytest.raises(ValueError):
        Event.from_dict(payload)


@pytest.mark.parametrize(
    "mutation",
    [
        {"session": "\ud800"},
        {"signature": "\udfff"},
        {"stdout_tail": "\ud800"},
        {"argv": ["cmd", "\ud800"]},
    ],
)
def test_event_rejects_unencodable_strings(mutation: dict) -> None:
    payload = sample_event().to_dict()
    payload.update(mutation)
    with pytest.raises(ValueError):
        Event.from_dict(payload)


def test_load_events_counts_hostile_fields_as_bad_lines(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    valid = sample_event().to_dict()
    huge = dict(valid, duration_ms=2**40)
    surrogate = dict(valid, session="\ud800")
    log.write_text(
        json.dumps(huge) + "\n" + json.dumps(surrogate) + "\n",
        encoding="utf-8",
    )
    events, bad_lines = load_events(log)
    assert events == []
    assert bad_lines == 2


def test_parse_ts_normalizes_to_utc() -> None:
    assert parse_ts("2026-12-08T10:00:00Z").isoformat() == "2026-12-08T10:00:00+00:00"
    assert (
        parse_ts("2026-12-08T11:00:00+01:00").isoformat()
        == "2026-12-08T10:00:00+00:00"
    )


def test_append_and_load_events(tmp_path) -> None:
    log = tmp_path / "nested" / "events.jsonl"
    event = sample_event()
    append_event(log, event)
    append_event(log, event)
    events, bad_lines = load_events(log)
    assert events == [event, event]
    assert bad_lines == 0


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permissions")
def test_append_event_creates_owner_only_log(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    append_event(log, sample_event())
    assert stat.S_IMODE(log.stat().st_mode) == 0o600


def test_load_events_skips_bad_lines_and_blank_lines(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    append_event(log, sample_event())
    with log.open("a", encoding="utf-8") as handle:
        handle.write("not json\n\n")
        handle.write(json.dumps({"v": 1, "ts": "bad"}) + "\n")
        handle.write("[1, 2, 3]\n")
    events, bad_lines = load_events(log)
    assert len(events) == 1
    assert bad_lines == 3


def test_load_events_empty_file(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    log.write_text("", encoding="utf-8")
    events, bad_lines = load_events(log)
    assert events == []
    assert bad_lines == 0


def test_load_events_missing_file(tmp_path) -> None:
    with pytest.raises(EventLogError, match="not found"):
        load_events(tmp_path / "missing.jsonl")


def test_load_events_rejects_directory(tmp_path) -> None:
    with pytest.raises(EventLogError, match="directory"):
        load_events(tmp_path)


def test_load_events_accepts_utf8_bom(tmp_path) -> None:
    log = tmp_path / "events.jsonl"
    line = json.dumps(sample_event().to_dict(), ensure_ascii=False)
    log.write_text("\ufeff" + line + "\n", encoding="utf-8")
    events, bad_lines = load_events(log)
    assert len(events) == 1
    assert bad_lines == 0
