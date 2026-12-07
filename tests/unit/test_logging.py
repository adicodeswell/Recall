"""Unit tests for secret redaction in structured logging."""

import logging

from app.core.logging import REDACTED, SecretRedactionFilter


def test_redacts_header_and_provider_keys() -> None:
    log_filter = SecretRedactionFilter(secrets=["super-secret-env-value"])
    record = logging.LogRecord(
        name="recall",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Request X-LLM-API-Key: gsk_1234567890abcdef and fallback %s",
        args=("super-secret-env-value",),
        exc_info=None,
    )

    assert log_filter.filter(record) is True
    assert "gsk_1234567890abcdef" not in record.msg
    assert "super-secret-env-value" not in record.msg
    assert REDACTED in record.msg
