"""Execute a command, stream its output, and append a bounded event record."""

from __future__ import annotations

import errno
import math
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Sequence

from .model import Event, append_event, normalize_signature, utc_now_iso
from .redact import redact_argv, redact_text

DEFAULT_TAIL_BYTES = 4096
_READ_CHUNK = 65536
_TIMEOUT_EXIT_CODE = 124


@dataclass(frozen=True)
class RunResult:
    """The normalized exit status and the event that was recorded."""

    exit_code: int
    event: Event


class _Tail:
    """Collect the last ``limit`` bytes of a stream plus its total length."""

    __slots__ = ("limit", "data", "total")

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.data = bytearray()
        self.total = 0

    def feed(self, chunk: bytes) -> None:
        self.total += len(chunk)
        if self.limit <= 0:
            return
        self.data.extend(chunk)
        excess = len(self.data) - self.limit
        if excess > 0:
            del self.data[:excess]

    def text(self) -> str:
        return bytes(self.data).decode("utf-8", errors="replace")


def _write_chunk(sink: BinaryIO | None, chunk: bytes) -> None:
    if sink is None:
        return
    try:
        sink.write(chunk)
    except TypeError:
        try:
            sink.write(chunk.decode("utf-8", errors="replace"))  # type: ignore[arg-type]
        except (BrokenPipeError, OSError):
            return
    except (BrokenPipeError, OSError):
        return
    try:
        sink.flush()
    except (BrokenPipeError, OSError):
        pass


def _pump(pipe, tail: _Tail, sink: BinaryIO | None) -> None:
    try:
        while True:
            chunk = pipe.read(_READ_CHUNK)
            if not chunk:
                break
            tail.feed(chunk)
            _write_chunk(sink, chunk)
    except (OSError, ValueError):
        pass
    finally:
        try:
            pipe.close()
        except OSError:
            pass


def _terminate(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    try:
        process.terminate()
    except OSError:
        pass
    try:
        process.wait(timeout=2)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        process.kill()
    except OSError:
        pass
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass


def _spawn_error_status(exc: OSError) -> tuple[int, str]:
    winerror = getattr(exc, "winerror", None)
    if exc.errno == errno.ENOENT or winerror == 2:
        return 127, "command not found"
    if exc.errno in (errno.EACCES, errno.EPERM) or winerror == 5:
        return 126, "permission denied"
    return 1, "cannot execute command"


def _warn(message: str) -> None:
    try:
        print(f"friction: {message}", file=sys.stderr)
    except (OSError, ValueError):
        pass


def _binary_stdio(stream) -> BinaryIO | None:
    return getattr(stream, "buffer", None)


def execute(
    argv: Sequence[str],
    log_path: str | Path,
    *,
    session: str = "default",
    tail_bytes: int = DEFAULT_TAIL_BYTES,
    timeout: float | None = None,
    do_redact: bool = True,
    stdout: BinaryIO | None = None,
    stderr: BinaryIO | None = None,
) -> RunResult:
    """Run ``argv`` without a shell, stream output, and append one event.

    The child's stdout and stderr are forwarded to ``stdout`` and ``stderr``
    (default: this process's binary stdio).  Only the last ``tail_bytes`` of
    each stream are stored, redacted by default.  The returned exit status is
    the child's status, ``128 + signal`` for a signaled process, ``124`` for a
    timeout, or ``130`` when interrupted.  Spawn failures become events with
    exit code 127 (missing command), 126 (permission), or 1 (other).
    """

    command = list(argv)
    if not command or any(not isinstance(item, str) for item in command):
        raise ValueError("argv must be a non-empty sequence of strings")
    if not command[0]:
        raise ValueError("command must not be empty")
    if tail_bytes < 0:
        raise ValueError("tail_bytes must be non-negative")
    if timeout is not None and (not math.isfinite(timeout) or timeout <= 0):
        raise ValueError("timeout must be a finite positive number")

    started = time.monotonic()
    started_ts = utc_now_iso()
    out_sink = stdout if stdout is not None else _binary_stdio(sys.stdout)
    err_sink = stderr if stderr is not None else _binary_stdio(sys.stderr)

    try:
        process = subprocess.Popen(
            command,
            stdin=None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
    except OSError as exc:
        status, label = _spawn_error_status(exc)
        detail = getattr(exc, "strerror", None) or str(exc)
        message = f"{label}: {command[0]} ({detail})"
        if err_sink is not None:
            _write_chunk(err_sink, (message + "\n").encode("utf-8"))
        else:
            _warn(message)
        duration_ms = max(0, int(round((time.monotonic() - started) * 1000)))
        stored_message = redact_text(message) if do_redact else message
        event = Event(
            ts=started_ts,
            session=session,
            signature=(
                redact_text(normalize_signature(command))
                if do_redact
                else normalize_signature(command)
            ),
            argv=tuple(redact_argv(command) if do_redact else command),
            exit_code=status,
            duration_ms=duration_ms,
            stderr_tail=stored_message,
            stderr_bytes=len(stored_message.encode("utf-8")),
            redacted=do_redact,
        )
        _record(log_path, event)
        return RunResult(exit_code=status, event=event)

    out_tail = _Tail(tail_bytes)
    err_tail = _Tail(tail_bytes)
    threads = [
        threading.Thread(
            target=_pump,
            args=(process.stdout, out_tail, out_sink),
            name="friction-stdout",
            daemon=True,
        ),
        threading.Thread(
            target=_pump,
            args=(process.stderr, err_tail, err_sink),
            name="friction-stderr",
            daemon=True,
        ),
    ]
    for thread in threads:
        thread.start()

    timed_out = False
    interrupted = False
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _terminate(process)
    except KeyboardInterrupt:
        interrupted = True
        _terminate(process)

    for thread in threads:
        thread.join(timeout=5)
    for pipe in (process.stdout, process.stderr):
        if pipe is not None and not getattr(pipe, "closed", True):
            try:
                pipe.close()
            except OSError:
                pass

    duration_ms = max(0, int(round((time.monotonic() - started) * 1000)))
    returncode = process.returncode if process.returncode is not None else -1

    signal: int | None = None
    if interrupted:
        exit_code = 130
    elif timed_out:
        exit_code = _TIMEOUT_EXIT_CODE
    elif returncode < 0:
        signal = -returncode
        exit_code = 128 + signal
    else:
        exit_code = returncode

    stdout_text = out_tail.text()
    stderr_text = err_tail.text()
    signature = normalize_signature(command)
    stored_argv = list(command)
    if do_redact:
        stdout_text = redact_text(stdout_text)
        stderr_text = redact_text(stderr_text)
        signature = redact_text(signature)
        stored_argv = redact_argv(command)

    event = Event(
        ts=started_ts,
        session=session,
        signature=signature,
        argv=tuple(stored_argv),
        exit_code=exit_code,
        duration_ms=duration_ms,
        timed_out=timed_out,
        signal=signal,
        stdout_tail=stdout_text,
        stderr_tail=stderr_text,
        stdout_bytes=out_tail.total,
        stderr_bytes=err_tail.total,
        redacted=do_redact,
    )
    _record(log_path, event)
    return RunResult(exit_code=exit_code, event=event)


def _record(log_path: str | Path, event: Event) -> None:
    try:
        append_event(log_path, event)
    except OSError as exc:
        _warn(f"could not write event log {log_path}: {exc}")
