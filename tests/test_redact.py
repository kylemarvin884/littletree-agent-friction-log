"""Tests for deterministic secret redaction."""

# secret-scan: file-ignore - synthetic credentials used to test redaction

from __future__ import annotations

from friction.redact import REDACTED, redact_argv, redact_text


def test_authorization_header_and_bearer_token() -> None:
    text = "Authorization: Bearer fakeBearerToken123456\nAuthorization: Basic dXNlcjpwYXNz"
    redacted = redact_text(text)
    assert "fakeBearerToken123456" not in redacted
    assert "dXNlcjpwYXNz" not in redacted
    assert redacted.count(REDACTED) == 2


def test_key_value_forms() -> None:
    text = (
        "OPENAI_API_KEY=sk-abcdefghijklmnop\n"
        "password: 'correct horse battery staple'\n"
        "X-Api-Key: fake-api-key-value\n"
        "api_token=fake-token-value"
    )
    redacted = redact_text(text)
    for secret in (
        "sk-abcdefghijklmnop",
        "correct horse battery staple",
        "fake-api-key-value",
        "fake-token-value",
    ):
        assert secret not in redacted
    assert REDACTED in redacted


def test_known_token_shapes() -> None:
    text = (
        "aws AKIAABCDEFGHIJKLMNOP\n"
        "github ghp_abcdefghijklmnopqrstuvwxyz\n"
        "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.signaturepart\n"
        "slack xoxb-1234567890-abcdefghij"
    )
    redacted = redact_text(text)
    assert "AKIAABCDEFGHIJKLMNOP" not in redacted
    assert "ghp_abcdefghijklmnopqrstuvwxyz" not in redacted
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
    assert "xoxb-1234567890-abcdefghij" not in redacted


def test_url_credentials() -> None:
    redacted = redact_text("fetching https://alice:hunter2@example.com/path")
    assert "alice" not in redacted
    assert "hunter2" not in redacted
    assert "https://[REDACTED]@example.com/path" in redacted


def test_url_credentials_allow_empty_user_and_slashes_in_password() -> None:
    text = (
        "redis://:s3cr3t@localhost:6379/0\n"
        "https://bob:pa/ss@example.com/path"
    )
    redacted = redact_text(text)
    assert "s3cr3t" not in redacted
    assert "pa/ss" not in redacted
    assert "redis://[REDACTED]@localhost:6379/0" in redacted
    assert "https://[REDACTED]@example.com/path" in redacted


def test_json_quoted_key_is_redacted() -> None:
    redacted = redact_text('{"api_key": "json-secret", "other": "kept"}')
    assert "json-secret" not in redacted
    assert '"api_key": [REDACTED]' in redacted
    assert "kept" in redacted


def test_curl_user_flag_is_redacted() -> None:
    redacted = redact_text("curl -u alice:hunter2 https://example.com --user=dev:passw0rd")
    assert "alice" not in redacted
    assert "hunter2" not in redacted
    assert "dev" not in redacted
    assert "passw0rd" not in redacted


def test_redact_argv_redacts_user_flag_value() -> None:
    assert redact_argv(["curl", "-u", "alice:hunter2", "https://example.com"]) == [
        "curl",
        "-u",
        REDACTED,
        "https://example.com",
    ]
    assert redact_argv(["curl", "--user", "alice:hunter2"]) == [
        "curl",
        "--user",
        REDACTED,
    ]


def test_private_key_block() -> None:
    text = (
        "before\n-----BEGIN OPENSSH PRIVATE KEY-----\n"
        "c2VjcmV0LWtleS1tYXRlcmlhbA==\n"
        "-----END OPENSSH PRIVATE KEY-----\nafter"
    )
    redacted = redact_text(text)
    assert "c2VjcmV0LWtleS1tYXRlcmlhbA==" not in redacted
    assert redacted.startswith("before\n")
    assert redacted.endswith("\nafter")


def test_pgp_private_key_block() -> None:
    text = (
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\n"
        "synthetic-key-material\n"
        "-----END PGP PRIVATE KEY BLOCK-----"
    )
    assert "synthetic-key-material" not in redact_text(text)


def test_truncated_private_key_is_redacted_to_end() -> None:
    redacted = redact_text("-----BEGIN RSA PRIVATE KEY-----\nabcdef")
    assert "abcdef" not in redacted


def test_ordinary_text_is_not_mangled() -> None:
    text = (
        "monkey=banana tokenizer=fast\n"
        "The token is not present here.\n"
        "secret sauce recipe\n"
        "keyboard shortcut"
    )
    assert redact_text(text) == text


def test_redaction_is_idempotent() -> None:
    once = redact_text("API_KEY=supersecret Authorization: Bearer abcdefgh")
    assert redact_text(once) == once


def test_redact_argv() -> None:
    assert redact_argv(["tool", "--api-key=fake", "safe"]) == [
        "tool",
        "--api-key=[REDACTED]",
        "safe",
    ]
