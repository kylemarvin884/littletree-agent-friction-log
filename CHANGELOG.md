# Changelog

All notable changes to this project are documented in this file.

## [1.0.0] - 2026-12-08

### Added

- `friction run` command that executes argv without a shell, streams stdout and
  stderr, and appends a JSONL event with exit status, duration, timeout flag,
  signal number, bounded output tails, and total byte counts.
- `friction report` command with deterministic Markdown and JSON output.
- Five analysis rules: repeated failure clusters, flaky commands, retry storms,
  slow outliers, and environment-class failures.
- Command-signature normalization for absolute paths, integers, UUIDs, ISO
  timestamps, temp paths, and `--flag=value` forms.
- Default redaction for bearer tokens, key/value credentials, well-known token
  shapes, URL credentials, and private-key blocks.
- Offline demo log with checked-in expected Markdown and JSON reports.
- Pytest coverage for the CLI, runner, model, redaction, analysis, and report
  rendering, including malformed lines, empty logs, missing files, timeouts,
  missing commands, and signal handling on POSIX.
- GitHub Actions CI for Python 3.10-3.12 on Linux and Windows.
- MIT license and project documentation.
