# Agent Friction Report

- Valid events: 19
- Bad lines skipped: 0
- Sessions: 1 (`demo`)
- Successes: 5
- Failures: 14
- Timeouts: 1
- Total command duration: 25.50 s

## Repeat failure clusters

| Signature | Failures | Exit codes | Sessions | First seen | Last seen |
| --- | ---: | --- | --- | --- | --- |
| `curl -s http://localhost:8000/health` | 4 | 7 | demo | 2026-12-08T10:00:27.000Z | 2026-12-08T10:00:57.000Z |
| `pytest -q` | 3 | 1 | demo | 2026-12-08T10:00:00.000Z | 2026-12-08T10:01:10.000Z |
| `pytest tests/test_api.py` | 2 | 1 | demo | 2026-12-08T10:00:12.000Z | 2026-12-08T10:00:25.000Z |
| `ruff check .` | 2 | 1 | demo | 2026-12-08T10:00:07.000Z | 2026-12-08T10:00:08.200Z |

## Flaky commands

| Signature | Successes | Failures | Invocations | Sessions |
| --- | ---: | ---: | ---: | --- |
| `pytest -q` | 2 | 3 | 5 | demo |

## Retry storms

| Signature | Session | Attempts | Failures | Span | First seen |
| --- | --- | ---: | ---: | ---: | --- |
| `pytest -q` | demo | 3 | 2 | 5.10 s | 2026-12-08T10:00:00.000Z |
| `curl -s http://localhost:8000/health` | demo | 4 | 4 | 30.00 s | 2026-12-08T10:00:27.000Z |

## Slow outliers

| Signature | Session | Duration | Session median | Ratio | Exit |
| --- | --- | ---: | ---: | ---: | ---: |
| `pytest tests/test_api.py` | demo | 12.30 s | 750 ms | 16.40x | 1 |
| `sleep <n>` | demo | 5.00 s | 750 ms | 6.67x | 124 |

## Environment failures

| Category | Signature | Count | Sessions | Sample |
| --- | --- | ---: | --- | --- |
| timeout | `sleep <n>` | 1 | demo | - |
| command not found | `pnpm install` | 1 | demo | `command not found: pnpm` |
| permission denied | `sudo apt-get install -y libpq-dev` | 1 | demo | `sudo: Permission denied` |
