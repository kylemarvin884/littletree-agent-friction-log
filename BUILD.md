# Build and Verification Log

Date: 2026-12-08

Environment: Windows x64, CPython 3.14.7, pytest 9.1.1. The local Python
launcher exposes only 3.14; the CI matrix covers Python 3.10, 3.11, and 3.12 on
Linux and Windows.

All commands below were run from the repository root unless a `cd` is shown.
Scratch files were written under `.build_tmp/` (gitignored) and removed after
verification.

## 1. Test suite

```bash
python -m pytest
```

Result:

```text
84 passed, 1 skipped in 8.24s
```

The skipped test is the POSIX signal-normalization test, which is explicitly
skipped on Windows. The suite uses no network access and no real secrets.

## 2. Demo determinism

```bash
python -m friction report --in demo/events.jsonl > .build_tmp/report-a.md
python -m friction report --in demo/events.jsonl > .build_tmp/report-b.md
cmp .build_tmp/report-a.md .build_tmp/report-b.md
cmp .build_tmp/report-a.md demo/expected-report.md
python -m friction report --in demo/events.jsonl --format json > .build_tmp/report-a.json
cmp .build_tmp/report-a.json demo/expected-report.json
```

Result:

```text
FINAL_DETERMINISTIC_OK
```

Two report runs were byte-identical, both raw report files matched the
checked-in expected files byte for byte, and the reports use LF newlines on
Windows. Fixture summary from the checked-in JSON report:

```text
19 events, 14 failures, 5 successes, 1 timeout
4 repeat-failure clusters
1 flaky command
2 retry storms
2 slow outliers
3 environment-class failures
```

The demo contains the pre-embedded repeated failures, flaky command, and slow
outliers required by the acceptance criteria, plus retry storms and all three
environment categories.

## 3. Wheel build and clean install

```bash
python -m pip wheel . --no-deps --no-build-isolation -w .build_tmp/wheels
python -m venv .build_tmp/venv
.build_tmp/venv/Scripts/python.exe -m pip install \
  --no-index --no-deps \
  .build_tmp/wheels/agent_friction_log-1.0.0-py3-none-any.whl
.build_tmp/venv/Scripts/friction.exe --version
```

Result:

```text
Successfully built agent-friction-log
Successfully installed agent-friction-log-1.0.0
friction 1.0.0
```

Quickstart from an empty directory using the installed console script:

```bash
cd .build_tmp/quick-final
../venv/Scripts/friction.exe run -- python -c "print('hello from friction')"
../venv/Scripts/friction.exe report --format json
```

Observed output:

```text
hello from friction
{"bad_lines":0,"events":1,"failures":0,"sessions":["default"],
 "sessions_count":1,"successes":1,"timeouts":0,"total_duration_ms":85}
```

The JSON above is shown reformatted; `total_duration_ms` is runtime data. The
same commands with the Markdown format produced a report with one successful
event and no findings.

## 4. Failure exit code and recording

```bash
python -m friction run --log .build_tmp/fail.jsonl -- \
  python -c "raise SystemExit(7)"
echo "RUN_EXIT=$?"
python -m friction report --in .build_tmp/fail.jsonl
```

Result:

```text
RUN_EXIT=7
```

The Markdown report showed one valid event, one failure, zero timeouts, and one
event in the log. The child's exit status was preserved.

## 5. Redaction acceptance

Two failing runs with a fake bearer token:

```bash
for i in 1 2; do
  python -m friction run --log .build_tmp/redact2.jsonl -- \
    python -c "import sys; print('Authorization: Bearer FAKE_TOKEN_1234567890', file=sys.stderr); raise SystemExit(1)" || true
done
if grep -q 'FAKE_TOKEN_1234567890' .build_tmp/redact2.jsonl; then
  echo LOG_LEAK
else
  echo LOG_REDACTED_OK
fi
python -m friction report --in .build_tmp/redact2.jsonl --format json \
  > .build_tmp/redact-report.json
if grep -q 'FAKE_TOKEN_1234567890' .build_tmp/redact-report.json; then
  echo REPORT_LEAK
else
  echo REPORT_REDACTED_OK
fi
grep -o '\[REDACTED\]' .build_tmp/redact-report.json | wc -l
```

Result:

```text
LOG_REDACTED_OK
REPORT_REDACTED_OK
2
```

The fake token was printed to the terminal by the child's stderr passthrough,
but it did not appear in the event log or the report; both contain
`[REDACTED]`.

## 6. Packaging contents

```bash
python -m zipfile -l .build_tmp/wheels/agent_friction_log-1.0.0-py3-none-any.whl
```

The wheel contains all eight package modules, entry-point metadata, and
`agent_friction_log-1.0.0.dist-info/licenses/LICENSE`.

## 7. CI

`.github/workflows/ci.yml` was written but not executed locally. It installs the
project with `.[dev]` and runs `python -m pytest` on:

- `ubuntu-latest` and `windows-latest`
- Python 3.10, 3.11, and 3.12

## Known limitations

- Only Python 3.14.7 is available locally, so 3.10-3.12 compatibility is
  covered by the CI matrix rather than a local run.
- `echo` is a shell builtin on Windows, and the runner deliberately does not use
  a shell. The quickstart uses `python -c "print(...)"` for cross-platform
  behavior; on POSIX, `friction run -- echo hi` runs the executable directly.
- A timeout terminates the direct child. Grandchildren are not tracked.
- Redaction is pattern-based and cannot cover every credential format.
- The POSIX signal test is skipped on Windows.
- Event appends are best-effort single writes without a cross-process file lock.
