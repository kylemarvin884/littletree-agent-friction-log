"""Event model, command-signature normalization, and JSONL persistence.

One event describes one executed command.  Events are appended as one compact
JSON object per line so that a session can be replayed and analyzed offline.
The module has no side effects beyond the explicit ``append_event`` and
``load_events`` helpers.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

SCHEMA_VERSION = 1
MAX_EXIT_CODE = 0xFFFFFFFF
# A command cannot credibly run longer than about 24 days.  Bounding the field
# keeps reports free of values that overflow float conversion or formatting.
MAX_DURATION_MS = 2**31 - 1
DEFAULT_LOG_PATH = Path(".friction") / "events.jsonl"

_TS_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$"
)

_POSIX_ABSOLUTE_RE = re.compile(r"^/")
_WINDOWS_ABSOLUTE_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\)")
# MSBuild and similar Windows tools use options such as /p:Configuration=Debug
# that would otherwise look like POSIX absolute paths.
_WINDOWS_SWITCH_RE = re.compile(r"^/[A-Za-z]:")
_INTEGER_RE = re.compile(r"^-?\d+$")
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_ISO_TOKEN_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$"
)
_TEMP_TOKEN_RE = re.compile(
    r"^(?:%TEMP%|%TMP%|\$TMPDIR|\$TMP|\$TEMP)(?:[\\/]|$)", re.IGNORECASE
)


class EventLogError(Exception):
    """Raised when an event log exists but cannot be read."""


@dataclass(frozen=True)
class Event:
    """A single recorded command execution.

    ``exit_code`` is the normalized status surfaced by the CLI.  When a
    process is terminated by a signal the stored value is ``128 + signal`` and
    ``signal`` holds the signal number.  A timeout is recorded as exit code
    124 with ``timed_out=True``.
    """

    ts: str
    session: str
    signature: str
    argv: tuple[str, ...]
    exit_code: int
    duration_ms: int
    timed_out: bool = False
    signal: int | None = None
    stdout_tail: str = ""
    stderr_tail: str = ""
    stdout_bytes: int = 0
    stderr_bytes: int = 0
    redacted: bool = False
    version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-ready representation of the event."""

        return {
            "v": self.version,
            "ts": self.ts,
            "session": self.session,
            "signature": self.signature,
            "argv": list(self.argv),
            "exit_code": self.exit_code,
            "duration_ms": self.duration_ms,
            "timed_out": self.timed_out,
            "signal": self.signal,
            "stdout_tail": self.stdout_tail,
            "stderr_tail": self.stderr_tail,
            "stdout_bytes": self.stdout_bytes,
            "stderr_bytes": self.stderr_bytes,
            "redacted": self.redacted,
        }

    @classmethod
    def from_dict(cls, obj: Any) -> "Event":
        """Validate and build an event from decoded JSON data.

        Unknown keys are ignored for forward compatibility.  Missing or
        malformed fields raise :class:`ValueError`.
        """

        if not isinstance(obj, dict):
            raise ValueError("event must be a JSON object")

        version = obj.get("v")
        if type(version) is not int or version != SCHEMA_VERSION:
            raise ValueError(f"unsupported event version: {version!r}")

        ts = _require_str(obj, "ts")
        parse_ts(ts)
        session = _require_str(obj, "session")
        signature = _require_str(obj, "signature")

        argv_raw = obj.get("argv")
        if not isinstance(argv_raw, list) or not argv_raw:
            raise ValueError("argv must be a non-empty list")
        if any(not isinstance(item, str) for item in argv_raw):
            raise ValueError("argv must contain only strings")
        for item in argv_raw:
            _ensure_encodable(item, "argv")

        exit_code = _require_int(
            obj, "exit_code", minimum=0, maximum=MAX_EXIT_CODE
        )
        duration_ms = _require_int(
            obj, "duration_ms", minimum=0, maximum=MAX_DURATION_MS
        )

        timed_out = obj.get("timed_out", False)
        if not isinstance(timed_out, bool):
            raise ValueError("timed_out must be a boolean")

        signal = obj.get("signal")
        if signal is not None and (type(signal) is not int or signal < 1):
            raise ValueError("signal must be a positive integer or null")

        stdout_tail = _optional_str(obj, "stdout_tail")
        stderr_tail = _optional_str(obj, "stderr_tail")
        redacted = obj.get("redacted", False)
        if not isinstance(redacted, bool):
            raise ValueError("redacted must be a boolean")

        stdout_bytes = obj.get("stdout_bytes")
        if stdout_bytes is None:
            stdout_bytes = len(stdout_tail.encode("utf-8"))
        elif type(stdout_bytes) is not int or stdout_bytes < 0:
            raise ValueError("stdout_bytes must be a non-negative integer")

        stderr_bytes = obj.get("stderr_bytes")
        if stderr_bytes is None:
            stderr_bytes = len(stderr_tail.encode("utf-8"))
        elif type(stderr_bytes) is not int or stderr_bytes < 0:
            raise ValueError("stderr_bytes must be a non-negative integer")

        return cls(
            ts=ts,
            session=session,
            signature=signature,
            argv=tuple(argv_raw),
            exit_code=exit_code,
            duration_ms=duration_ms,
            timed_out=timed_out,
            signal=signal,
            stdout_tail=stdout_tail,
            stderr_tail=stderr_tail,
            stdout_bytes=stdout_bytes,
            stderr_bytes=stderr_bytes,
            redacted=redacted,
            version=version,
        )


def _ensure_encodable(value: str, key: str) -> str:
    """Reject strings that cannot be written back as UTF-8.

    JSON can decode lone surrogate escapes even though they cannot be encoded,
    which would crash report rendering instead of counting a bad line.
    """

    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{key} contains invalid characters") from exc
    return value


def _require_str(obj: dict[str, Any], key: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be a non-empty string")
    return _ensure_encodable(value, key)


def _optional_str(obj: dict[str, Any], key: str) -> str:
    value = obj.get(key, "")
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string")
    return _ensure_encodable(value, key)


def _require_int(
    obj: dict[str, Any], key: str, *, minimum: int, maximum: int | None = None
) -> int:
    value = obj.get(key)
    if type(value) is not int:
        raise ValueError(f"{key} must be an integer")
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f"{key} is out of range")
    return value


def parse_ts(value: str) -> datetime:
    """Parse an event timestamp into an aware UTC datetime.

    Only ISO-8601 date-times with an explicit timezone are accepted.  This
    keeps ordering rules deterministic across platforms and Python versions.
    """

    if not isinstance(value, str) or not _TS_RE.match(value):
        raise ValueError(f"invalid timestamp: {value!r}")
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:  # defensive; the regex requires a timezone
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def utc_now_iso() -> str:
    """Return the current UTC timestamp with millisecond precision."""

    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _normalize_value(value: str) -> str | None:
    """Normalize one easily varying token, or return ``None`` if unchanged."""

    if (
        _POSIX_ABSOLUTE_RE.match(value)
        and not _WINDOWS_SWITCH_RE.match(value)
    ) or _WINDOWS_ABSOLUTE_RE.match(value):
        return "<path>"
    if _INTEGER_RE.fullmatch(value):
        return "<n>"
    if _UUID_RE.fullmatch(value):
        return "<id>"
    if _ISO_TOKEN_RE.fullmatch(value):
        return "<ts>"
    if _TEMP_TOKEN_RE.match(value):
        return "<tmp>"
    return None


def _normalize_argument(argument: str) -> str:
    if (
        "=" in argument
        and not argument.startswith("=")
        and not _WINDOWS_SWITCH_RE.match(argument)
    ):
        name, value = argument.split("=", 1)
        if name and value:
            normalized = _normalize_value(value)
            if normalized is not None:
                return f"{name}={normalized}"
    normalized = _normalize_value(argument)
    return argument if normalized is None else normalized


def _executable_name(token: str) -> str:
    stripped = token.rstrip("\\/")
    if not stripped:
        return token
    return re.split(r"[\\/]", stripped)[-1] or token


def normalize_signature(argv: Sequence[str]) -> str:
    """Build a stable signature from a command argument vector.

    The executable is reduced to its base name.  Arguments that are absolute
    paths, integers, UUIDs, ISO timestamps or temp paths become placeholders.
    ``--flag=<varying value>`` is normalized the same way.  Every other token
    is preserved verbatim, which keeps unrelated commands from being merged.
    """

    if not argv or any(not isinstance(item, str) for item in argv):
        raise ValueError("argv must be a non-empty sequence of strings")
    parts = [_executable_name(argv[0])]
    parts.extend(_normalize_argument(argument) for argument in argv[1:])
    return " ".join(parts)


def append_event(path: str | Path, event: Event) -> None:
    """Append one event to a JSONL file, creating parent directories."""

    target = Path(path)
    if str(target.parent) not in ("", "."):
        target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event.to_dict(), ensure_ascii=False, separators=(",", ":"))
    # Create the log readable only by the owner; redaction is best-effort, so
    # unrecognized secrets must not become world-readable.
    fd = os.open(
        str(target), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600
    )
    try:
        if os.name == "posix":
            try:
                os.fchmod(fd, 0o600)
            except OSError:
                pass
        stream = os.fdopen(fd, "a", encoding="utf-8", newline="\n")
    except BaseException:
        os.close(fd)
        raise
    with stream:
        stream.write(line + "\n")


def load_events(path: str | Path) -> tuple[list[Event], int]:
    """Read a JSONL event log.

    Returns ``(events, bad_lines)``.  Blank lines are ignored.  Non-blank lines
    that are not valid events are skipped and counted.  A missing or unreadable
    file raises :class:`EventLogError`.
    """

    target = Path(path)
    if target.is_dir():
        raise EventLogError(f"event log is a directory: {target}")
    events: list[Event] = []
    bad_lines = 0
    try:
        with target.open("r", encoding="utf-8-sig") as handle:
            for line in handle:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    events.append(Event.from_dict(json.loads(stripped)))
                except (ValueError, TypeError, json.JSONDecodeError):
                    bad_lines += 1
    except FileNotFoundError as exc:
        raise EventLogError(f"event log not found: {target}") from exc
    except IsADirectoryError as exc:
        raise EventLogError(f"event log is a directory: {target}") from exc
    except PermissionError as exc:
        raise EventLogError(f"cannot read event log {target}: permission denied") from exc
    except UnicodeDecodeError as exc:
        raise EventLogError(f"event log is not valid UTF-8: {target}") from exc
    except OSError as exc:
        raise EventLogError(f"cannot read event log {target}: {exc}") from exc
    return events, bad_lines
