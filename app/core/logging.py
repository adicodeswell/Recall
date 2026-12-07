"""Structured logging configuration with automatic secret redaction."""

import logging
import re
from typing import Iterable

REDACTED = "[REDACTED]"

_HEADER_SECRET_PATTERN = re.compile(
    r"(?i)(x-llm-api-key|authorization|api[_-]?key)\s*[:=]\s*['\"]?([^\s,'\";]+)['\"]?"
)
_KEY_PREFIX_PATTERN = re.compile(r"\b(sk-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{8,})\b")


class SecretRedactionFilter(logging.Filter):
    """Redact API keys and configured secrets from log records."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        """Initialize the filter with known secret strings to mask."""
        super().__init__()
        self._secrets = [secret for secret in secrets if secret]

    def redact(self, text: str) -> str:
        """Return text with all known secrets and key-like tokens masked."""
        masked = _HEADER_SECRET_PATTERN.sub(rf"\1={REDACTED}", text)
        masked = _KEY_PREFIX_PATTERN.sub(REDACTED, masked)
        for secret in self._secrets:
            if secret in masked:
                masked = masked.replace(secret, REDACTED)
        return masked

    def filter(self, record: logging.LogRecord) -> bool:
        """Sanitize the formatted message and arguments in-place."""
        message = record.getMessage()
        record.msg = self.redact(message)
        record.args = ()
        if record.exc_text:
            record.exc_text = self.redact(record.exc_text)
        return True


def configure_logging(level: int = logging.INFO, secrets: Iterable[str] = ()) -> logging.Logger:
    """Configure application logging with secret redaction."""
    logger = logging.getLogger("recall")
    logger.setLevel(level)
    logger.handlers.clear()

    handler = logging.StreamHandler()
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    handler.setFormatter(formatter)
    handler.addFilter(SecretRedactionFilter(secrets=secrets))

    logger.addHandler(handler)
    logger.propagate = False
    return logger
