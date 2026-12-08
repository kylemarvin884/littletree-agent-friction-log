# Security

## What this tool stores

`friction run` executes commands supplied by the user and records:

- the command argument vector (redacted by default),
- exit status and duration,
- the last 4 KiB of stdout and stderr by default (redacted by default),
- byte counts for the full streams.

It does not record the full output, environment variables, working directory, or
command-line history. It makes no network requests and calls no models. On POSIX
systems the event log is created with owner-only (`0600`) permissions.

## Redaction limits

Redaction is pattern-based and best-effort. It covers common credential forms
listed in the README, but it cannot recognize every secret format. A secret that
does not match a known pattern will be stored in the output tail.

Do not run commands that print secrets through this tool unless you have
reviewed the resulting log. Treat event logs with the same care as terminal
output, and use `--no-redact` only for trusted local data.

## Reporting a vulnerability

If you find a security issue, avoid posting live credentials or personal data
in a public issue. Use the repository's private security-advisory feature when
available. Otherwise, open an issue that describes the impact and reproduction
steps with all sensitive values replaced by placeholders.

Please include:

- the affected version or commit,
- the Python version and operating system,
- a minimal reproduction,
- the expected and observed behavior.

## Supported versions

The latest release on the default branch is supported with security fixes.
