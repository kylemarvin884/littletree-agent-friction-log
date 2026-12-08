"""Pattern-based secret redaction for stored output tails and argv.

Redaction is intentionally deterministic and conservative: it covers common
credential shapes and key/value names, but it is not a data-loss-prevention
system.  Callers should still avoid running commands that print secrets.
"""

from __future__ import annotations

import re
from typing import Sequence

REDACTED = "[REDACTED]"

# Full private-key blocks.  An unterminated block (for example because the
# output tail was truncated) is redacted through the end of the captured text.
_PEM_BLOCK_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
    r".*?(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|\Z)",
    re.DOTALL,
)

# Authorization headers, including scheme-prefixed values.
_AUTH_HEADER_RE = re.compile(
    r"(?im)\b(authorization\s*[:=]\s*)"
    r"(?:bearer|basic|digest|token)\s+[^\s,;]+"
)

_BEARER_RE = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{4,}")

_URL_CREDENTIALS_RE = re.compile(
    r"(?i)\b([a-z][a-z0-9+.-]*://)([^\s:@/]*):([^\s@]+)@"
)

# ``curl -u user:password`` and equivalent ``--user`` arguments.
_USER_FLAG_RE = re.compile(
    r"(?i)(?<![\w-])((?:--user|-u)(?:\s+|=))(\S+:\S+)"
)

# Well-known token shapes.  These are matched even when they appear as a bare
# argument or message rather than a ``name=value`` pair.
_KNOWN_TOKEN_PATTERNS = (
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bnpm_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bsk_(?:live|test)_[A-Za-z0-9]{10,}\b"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(
        r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"
    ),
)

_KEY_NAMES = (
    r"api[_-]?key|access[_-]?key|secret[_-]?key|private[_-]?key|"
    r"signing[_-]?key|encryption[_-]?key|client[_-]?secret|"
    r"api[_-]?token|access[_-]?token|auth[_-]?token|refresh[_-]?token|"
    r"session[_-]?token|bearer[_-]?token|x-api-key|token|secret|"
    r"password|passwd|credentials?|authorization"
)

_KEY_VALUE_RE = re.compile(
    rf"(?i)([\"']?)\b({_KEY_NAMES})\b([\"']?\s*[:=]\s*)"
    r"(\"[^\"]*\"|'[^']*'|[^\s\"',;]+)"
)

# Uppercase environment-style names ending in a credential word.  This covers
# *_KEY / *_TOKEN / *_SECRET / *PASSWORD without redacting lowercase prose such
# as "monkey=banana".
_ENV_ASSIGNMENT_RE = re.compile(
    r"\b([A-Z][A-Z0-9_]{0,80}(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD))\b"
    r"(\s*=\s*)"
    r"(\"[^\"]*\"|'[^']*'|[^\s\"',;]+)"
)


def _replace_key_value(match: re.Match[str]) -> str:
    return (
        f"{match.group(1)}{match.group(2)}"
        f"{match.group(3)}{REDACTED}"
    )


def _replace_env_assignment(match: re.Match[str]) -> str:
    return f"{match.group(1)}{match.group(2)}{REDACTED}"


def redact_text(text: str) -> str:
    """Return ``text`` with recognized credentials replaced by ``[REDACTED]``.

    The operation is idempotent: running it twice produces the same result as
    running it once.
    """

    if not text:
        return text

    text = _PEM_BLOCK_RE.sub(REDACTED, text)
    text = _AUTH_HEADER_RE.sub(r"\1" + REDACTED, text)
    text = _BEARER_RE.sub("Bearer " + REDACTED, text)
    text = _URL_CREDENTIALS_RE.sub(r"\1" + REDACTED + "@", text)
    text = _USER_FLAG_RE.sub(r"\1" + REDACTED, text)
    for pattern in _KNOWN_TOKEN_PATTERNS:
        text = pattern.sub(REDACTED, text)
    text = _KEY_VALUE_RE.sub(_replace_key_value, text)
    text = _ENV_ASSIGNMENT_RE.sub(_replace_env_assignment, text)
    return text


def redact_argv(argv: Sequence[str]) -> list[str]:
    """Redact every string in a command argument vector."""

    redacted: list[str] = []
    redact_next = False
    for item in argv:
        if redact_next:
            redacted.append(REDACTED)
            redact_next = False
            continue
        redacted.append(redact_text(item))
        if item in ("-u", "--user"):
            redact_next = True
    return redacted
