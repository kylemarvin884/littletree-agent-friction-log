# Agent Friction Log

Passive, deterministic command friction recording for coding-agent and CI sessions.

Agent Friction Log records what happened at the process boundary instead of
asking an agent to remember it: `friction run` executes a command, streams its
output, and appends one structured event. `friction report` turns any event log
into a stable Markdown or JSON report that identifies repeated failures, flaky
commands, retry storms, slow outliers, and environment-class failures.

## Why this exists

A common observation in coding-agent workflows is that asking the agent to
record its own problems during a long task often produces almost nothing
([discussion](https://news.ycombinator.com/item?id=50805448)). The agent's final
summary tends to keep conclusions and discard the friction that produced them,
while a terminal scrollback is not a queryable record.

This project takes the collection and attribution out of the agent's hands. It
uses no model, makes no network requests, and needs no API key. The trend that
motivated it is context, not a dependency: the tool remains useful for any
scripted or interactive session.

## Features

- **Record while running** - `friction run -- <command>` executes argv without a
  shell, forwards stdout/stderr live, and exits with the child's status.
- **Bounded capture** - only the last 4 KiB of each stream is stored by default
  (`--tail-bytes` changes the bound); total byte counts are retained.
- **Redaction before storage** - common credential shapes (Bearer tokens, API
  keys, private keys, URLs with credentials) are replaced with `[REDACTED]`.
- **Five deterministic rules** - repeated failure clusters, flaky commands,
  retry storms, slow outliers, and environment failures (timeout, missing
  command, permission denied).
- **Stable reports** - Markdown and JSON output has no report-generation
  timestamp, randomness, or unordered dictionaries; the same log always yields
  the same bytes. Report stdout is UTF-8 with LF newlines on every platform.
- **Offline replay** - `friction report --in history.jsonl` works after the
  session has ended, on another machine, with no network.

## Requirements

- Python 3.10 or newer.
- No third-party runtime dependencies. Tests use `pytest`.

## Install

From a clean checkout:

```bash
python -m pip install -e .
friction --version
```

You can also run the package directly without installing it:

```bash
python -m friction --version
```

## Quickstart

Record a command and report on it:

```bash
python -m friction run -- python -c "print('hello from friction')"
python -m friction report
```

The event is appended to `.friction/events.jsonl` by default. The second command
prints a Markdown report to stdout.

To reproduce the checked-in demo session:

```bash
python -m friction report --in demo/events.jsonl
python -m friction report --in demo/events.jsonl --format json
```

The demo contains pre-embedded repeated failures, a flaky command, a retry
storm, slow outliers, and all three environment categories. Its expected output
is checked in as `demo/expected-report.md` and `demo/expected-report.json`.

On POSIX shells the two quickstart commands can be chained:

```bash
python -m friction run -- python -c "print('hello from friction')" && python -m friction report
```

## Usage

### Recording a command

```text
friction run [options] -- COMMAND [ARG ...]
```

Everything after `--` is passed to the command as an argument vector. No shell
is involved, so pipes, globs, and redirections must be explicit:

```bash
friction run -- bash -lc "npm test 2>&1 | tail -n 20"
```

Options:

| Option | Default | Meaning |
| --- | --- | --- |
| `--log PATH` | `.friction/events.jsonl` | JSONL file to append to |
| `--session NAME` | `$FRICTION_SESSION` or `default` | Session label used by analysis |
| `--tail-bytes N` | `4096` | Maximum bytes stored per output stream; `0` stores none |
| `--timeout SECONDS` | none | Kill the direct child after this many seconds |
| `--no-redact` | off | Store output and argv without redaction |

Examples:

```bash
# A failing command still gets recorded, and the CLI exits with its status.
friction run -- python -c "raise SystemExit(3)"

# Record into a named session with a short timeout.
friction run --session ci-42 --timeout 30 -- pytest -q

# Keep only the last 1 KiB of each stream.
friction run --tail-bytes 1024 -- python -m build
```

Exit status:

- The child's exit status is returned unchanged. On Windows a native process
  exit code above 255 is preserved as reported by the platform.
- A process terminated by a signal is recorded and returned as `128 + signal`.
- A timeout returns `124` and sets `timed_out` in the event.
- A missing executable returns `127`; a permission error returns `126`.
- An interrupted run returns `130`.
- Invalid usage returns `2`.

### Generating a report

```text
friction report [--in PATH] [--format markdown|json] [--no-redact]
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--in PATH` | `.friction/events.jsonl` | Event log to analyze |
| `--format` | `markdown` | `markdown` or `json` |
| `--no-redact` | off | Do not redact data loaded from the log |

Reports exit `0` even when findings exist. A missing or unreadable log exits
`2`. Malformed lines are skipped, counted in the report, and do not stop
analysis.

```bash
friction report --in demo/events.jsonl
friction report --in demo/events.jsonl --format json > friction.json
```

## Event format

Each line of the event log is one JSON object:

```json
{"v":1,"ts":"2026-12-08T10:00:00.000Z","session":"demo","signature":"pytest -q","argv":["pytest","-q"],"exit_code":1,"duration_ms":1830,"timed_out":false,"signal":null,"stdout_tail":"","stderr_tail":"FAILED tests/test_api.py::test_health","stdout_bytes":0,"stderr_bytes":37,"redacted":true}
```

Core fields:

| Field | Meaning |
| --- | --- |
| `v` | Schema version, currently `1` |
| `ts` | UTC start time with an explicit timezone |
| `session` | User-supplied grouping label |
| `signature` | Normalized command used for clustering |
| `argv` | Executed argument vector (redacted by default) |
| `exit_code` | Normalized exit status (`128 + signal`, `124` for timeout) |
| `duration_ms` | Monotonic wall-clock duration |
| `timed_out` | Whether the CLI killed the child for exceeding `--timeout` |
| `signal` | Signal number if the child was terminated by one, else `null` |
| `stdout_tail` / `stderr_tail` | Bounded, redacted output tails |
| `stdout_bytes` / `stderr_bytes` | Total bytes produced, even if the tail is smaller |
| `redacted` | Whether redaction was enabled when the event was written |

Only this JSONL format is accepted. Vendor-specific agent transcripts are out
of scope.

## Analysis rules

All rules are pure functions over the event list. The report contains no clock
value and no randomly ordered data.

| Section | Rule |
| --- | --- |
| Repeat failure clusters | Same signature with at least two non-zero exits |
| Flaky commands | Same signature has at least one success and one failure |
| Retry storms | At least three consecutive invocations with the same signature in one session, where each adjacent gap is at most 60 seconds |
| Slow outliers | Duration at least 3x the median duration of that session; sessions with a zero median are skipped |
| Environment failures | Timeout flag, exit code 127/9009 or a command-not-found message, exit code 126 or a permission/root message |

Signature normalization intentionally changes only clearly variable tokens:

- The executable becomes its base name.
- Absolute POSIX and Windows paths become `<path>`. Windows-style options such
  as `/p:Configuration=Debug` are not treated as paths.
- Integers become `<n>`; UUIDs become `<id>`.
- ISO timestamps become `<ts>`; temp-path prefixes become `<tmp>`.
- `--flag=value` applies the same rules to the value.
- Relative paths and all other tokens are kept, which avoids merging unrelated
  commands.

The JSON report lists findings in deterministic order with the same rules. The
Markdown and JSON reports both use the raw event timestamps for "first seen" and
"last seen"; the time of report generation is never included.

## Configuration

There is no configuration file. Runtime behavior is configured with the CLI
flags above and one environment variable:

| Variable | Effect |
| --- | --- |
| `FRICTION_SESSION` | Default session label for `friction run` when `--session` is absent |

The default log is relative to the current working directory. Use
`--log`/`--in` to keep separate logs per project or CI job.

## Redaction and data handling

By default `friction run` redacts before writing, and `friction report` redacts
again when reading, so replaying an old unredacted log does not leak recognized
secrets into a shared report. `--no-redact` disables the respective step.

Covered shapes include:

- `Authorization: Bearer ...`, Basic and Digest header values.
- `api_key=`, `token:`, `client_secret=`, `password=`, quoted JSON keys such as
  `"api_key": "..."`, `X-Api-Key:`, uppercase `*_KEY`, `*_TOKEN`, `*_SECRET`,
  and `*PASSWORD` assignments.
- `sk-...`, GitHub, npm, Slack, AWS, Google API, and JWT-shaped tokens.
- URLs containing `user:password@` (including an empty user or a password that
  contains `/`), and `curl -u`/`--user user:password` arguments.
- PEM private-key blocks and PGP private-key blocks, including tails truncated
  before the end marker.

Redaction is best-effort pattern matching, not a guarantee. Do not run commands
that print secrets, and inspect a log before sharing it. Store logs with the
same care as terminal output. On POSIX systems the event log is created with
owner-only (`0600`) permissions.

## Project structure

```text
.
├── friction/
│   ├── __init__.py       package version
│   ├── __main__.py       python -m friction entry point
│   ├── analyze.py        deterministic findings
│   ├── cli.py            run/report argument parsing and dispatch
│   ├── model.py          event model, signatures, JSONL I/O
│   ├── redact.py         credential redaction
│   ├── report.py         Markdown and JSON rendering
│   └── runner.py         subprocess execution and bounded capture
├── demo/
│   ├── events.jsonl
│   ├── expected-report.md
│   └── expected-report.json
├── tests/
├── .github/workflows/ci.yml
├── pyproject.toml
└── README.md
```

## Testing

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

The suite covers event validation, normalization, redaction, bounded capture,
timeouts, missing commands, signal normalization on POSIX, bad log lines, empty
logs, missing files, report determinism, and byte-for-byte demo output. Tests
make no network requests and use no secrets.

CI runs the suite on Python 3.10, 3.11, and 3.12 on Linux and Windows.

## Limitations

- Commands are executed directly, not through a shell. Shell syntax must be
  supplied explicitly (for example `bash -lc "..."`); the recorded signature is
  then the shell invocation.
- Only commands run through `friction run` are recorded. The project does not
  parse vendor transcripts or terminal scrollback.
- A timeout kills the direct child. On platforms without process-tree control,
  grandchildren may survive and keep a pipe open.
- Event appends are best-effort single writes. There is no cross-process lock,
  so concurrent writers can interleave at the OS level.
- Output tails are bounded before redaction; a stored redacted string can be
  slightly larger than `--tail-bytes`.
- Redaction is pattern-based and will miss unconventional secrets. It can also
  redact a legitimate value whose key name looks like a credential.
- Environment classification is heuristic, based on the timeout flag, exit
  codes, and message patterns.
- Durations are monotonic wall-clock measurements, not CPU time.
- Streaming stdout and stderr are forwarded by separate reader threads, so
  cross-stream ordering is not guaranteed (the same is true of a terminal).
- The trend discussion motivates the project but is not used as statistical
  evidence for any claim about agent behavior.

## License

MIT. See [LICENSE](LICENSE).
