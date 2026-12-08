# Contributing

Thanks for considering a contribution. This project is intentionally small,
stdlib-only at runtime, and deterministic.

## Development setup

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

Python 3.10 or newer is required. There are no runtime dependencies.

## Guidelines

- Keep runtime code within the Python standard library.
- Keep analysis functions pure: no clock, network, randomness, or filesystem
  access. Reports must remain byte-stable for a fixed log.
- Add or update tests for every behavior change, including malformed input and
  boundary values.
- Do not commit generated caches, virtual environments, local logs, or secrets.
- Do not add absolute local filesystem paths to committed files.
- Keep signature-normalization and redaction changes narrow. Broad rules can
  merge unrelated commands or silently destroy useful output.
- If you change demo events or report output, regenerate both expected files:

  ```bash
  python -m friction report --in demo/events.jsonl > demo/expected-report.md
  python -m friction report --in demo/events.jsonl --format json > demo/expected-report.json
  ```

- Run the full test suite before opening a pull request:

  ```bash
  python -m pytest
  ```

## Testing conventions

- Tests must not require network access, secrets, or a particular shell.
- Use `sys.executable` rather than bare `python`, `sh`, or `bash` in tests.
- Use fixed timestamps in analysis fixtures.
- Prefer asserting behavior and output bytes over implementation details.

## Reporting issues

Include the Python version, operating system, the command you ran, and the
smallest log excerpt that reproduces the problem. Remove credentials and
personal data from logs before attaching them.
