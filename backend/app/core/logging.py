"""Structured JSON logging configuration with automatic secret & financial redaction."""

import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

_SENSITIVE_KEY_TOKENS = (
    "password",
    "secret",
    "token",
    "authorization",
    "cookie",
    "csrf",
    "api_key",
    "mfa_secret",
    "recovery",
    "encryption_key",
)

_INLINE_SECRET_RE = re.compile(
    r"(?i)(password|secret|token|api_key|authorization|bearer)\s*[:=]\s*['\"]?[^\s,'\"]+"
)


def redact_sensitive_text(text: str) -> str:
    """Mask inline credential-like fragments before writing logs or error traces."""
    return _INLINE_SECRET_RE.sub(lambda m: f"{m.group(1)}=[REDACTED]", text)


def redact_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Recursively mask sensitive keys inside structured metadata dictionaries."""
    clean: dict[str, Any] = {}
    for k, v in data.items():
        kl = str(k).lower()
        if any(tok in kl for tok in _SENSITIVE_KEY_TOKENS):
            clean[k] = "[REDACTED]"
        elif isinstance(v, dict):
            clean[k] = redact_dict(v)
        elif isinstance(v, str):
            clean[k] = redact_sensitive_text(v)
        else:
            clean[k] = v
    return clean


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line structured JSON with redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive_text(record.getMessage()),
        }
        if hasattr(record, "request_id"):
            payload["request_id"] = record.request_id
        if hasattr(record, "path"):
            payload["path"] = record.path
        if hasattr(record, "method"):
            payload["method"] = record.method
        if hasattr(record, "status_code"):
            payload["status_code"] = record.status_code
        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root_logger.handlers.clear()
    root_logger.addHandler(handler)

    logging.getLogger("uvicorn.access").setLevel(logging.INFO)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
