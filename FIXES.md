# Fixes

## Round 1 - security/product review

- **Synthetic-credential scan markers**: added `# secret-scan: file-ignore` to
  the first five lines of `tests/test_cli.py`, `tests/test_runner.py`,
  `tests/test_analyze.py`, and `tests/test_report.py`, matching
  `tests/test_redact.py`. The marker is used only for synthetic values.
- **Non-finite timeouts**: `friction run --timeout inf|nan` is now rejected by
  argument parsing, and `execute()` rejects non-finite values before spawning.
  Previously `inf` raised an uncaught `OverflowError` on Windows.
- **Hostile but schema-valid events**: `Event.from_dict` bounds `duration_ms`
  and rejects strings that cannot be encoded as UTF-8 (lone surrogates), so a
  malformed log line is counted as bad instead of crashing `report`.
- **Redaction coverage**: quoted JSON keys, `curl -u`/`--user` credentials,
  URLs with an empty user or a password containing `/`, and PGP private-key
  blocks are now redacted. `redact_argv` also handles `-u`/`--user` pairs.
- **Markdown/terminal injection**: report rendering strips ANSI escapes and
  control characters and escapes `&`, `<`, `>` in plain cells.
- **Empty command**: `friction run -- ""` now fails as a usage error and writes
  no event, keeping writer and reader constraints consistent.
- **Single spawn diagnostic**: a missing or non-executable command is reported
  once instead of once via stderr and once via the warning path.
- **Windows switch normalization**: tokens such as `/p:Configuration=Debug`
  are no longer treated as POSIX absolute paths and are not merged.
- **Log permissions**: on POSIX the event log is created/opened with `0600`.
- **Documentation**: clarified that reports omit only the generation timestamp,
  and documented the new redaction shapes and log permissions.

Verification:

```bash
python -m pytest
python -m friction run -- python -c "print('hello from friction')"
python -m friction report
python -m friction report --in demo/events.jsonl
python -m friction report --in demo/events.jsonl --format json
```

Result: `103 passed, 2 skipped` (the two POSIX-only tests are skipped on
Windows). The quickstart, demo Markdown/JSON reports, and the checked-in
`demo/expected-report.*` files remain byte-identical across runs.
