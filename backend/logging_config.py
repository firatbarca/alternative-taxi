"""Structured JSON logging with automatic PII and secret scrubbing."""

from __future__ import annotations

import logging
from collections.abc import MutableMapping
from typing import Any

import structlog

SENSITIVE_KEY_TOKENS = (
    "secret",
    "token",
    "password",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "encryption_key",
)
ADDRESS_KEY_TOKENS = ("address", "origin", "destination", "home_address", "work_address")
COORDINATE_KEYS = frozenset({"lat", "lon", "latitude", "longitude", "coords", "coordinates"})


def truncate_address_for_log(value: str) -> str:
    """Return a privacy-safe truncated address (max 10 chars + '...')."""
    stripped = value.strip()
    return f"{stripped[:10]}..." if len(stripped) > 10 else stripped


def _scrub_event_dict(
    _logger: Any,
    _method_name: str,
    event_dict: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    """Redact secrets, raw coordinates, and full addresses from every structured log entry."""
    for key in list(event_dict.keys()):
        lower_key = key.lower()
        val = event_dict[key]
        if any(tok in lower_key for tok in SENSITIVE_KEY_TOKENS):
            event_dict[key] = "[REDACTED]"
        elif lower_key in COORDINATE_KEYS:
            event_dict[key] = "[REDACTED_COORDS]"
        elif any(tok in lower_key for tok in ADDRESS_KEY_TOKENS) and isinstance(val, str):
            event_dict[key] = truncate_address_for_log(val)
    return event_dict


class AccessLogQueryFilter(logging.Filter):
    """Drop query strings from Uvicorn access logs; they can hold addresses and coordinates."""

    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn access args: (client_addr, method, full_path, http_version, status_code)
        if isinstance(record.args, tuple) and len(record.args) >= 3:
            args = list(record.args)
            args[2] = str(args[2]).split("?", 1)[0]
            record.args = tuple(args)
        return True


def _silence_url_logging() -> None:
    """Keep request URLs, which carry addresses and coordinates, out of standard-library logs."""
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, AccessLogQueryFilter) for item in access_logger.filters):
        access_logger.addFilter(AccessLogQueryFilter())


def configure_logging(log_level: str = "INFO") -> None:
    """Configure stdlib logging and structlog with PII redaction."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(level=level, format="%(message)s")
    _silence_url_logging()

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _scrub_event_dict,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
