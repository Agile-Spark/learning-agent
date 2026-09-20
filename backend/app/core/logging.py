"""Structured JSON logging for API / worker (T0.3).

Field contract (04 §6.1 / 联评-云舟 §6.1):
  required on request completion: timestamp, level, service, request_id, route, latency_ms
  optional when present: trace_id, error_code, user_id
"""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

# Per-request correlation (set by RequestId / Observability middleware).
request_id_var: ContextVar[str] = ContextVar("request_id", default="")
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")
route_var: ContextVar[str] = ContextVar("route", default="")
user_id_var: ContextVar[str] = ContextVar("user_id", default="")
service_var: ContextVar[str] = ContextVar("service", default="api")
error_code_var: ContextVar[str | None] = ContextVar("error_code", default=None)

# Keys that must never appear in log extra / message payloads.
SENSITIVE_LOG_KEYS = frozenset(
    {
        "password",
        "passwd",
        "password_hash",
        "password_confirm",
        "new_password",
        "secret",
        "token",
        "reset_token",
        "reset_link",
        "verification_code",
        "email_code",
        "smtp_password",
        "access_token",
        "refresh_token",
        "authorization",
        "cookie",
        "set-cookie",
        "api_key",
        "apikey",
        "private_key",
        "credit_card",
        "card_number",
        "cvv",
        "thinking",
        "chain_of_thought",
        "raw_code",
    }
)


def _utc_timestamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _scrub(value: Any) -> Any:
    """Recursively drop sensitive keys from structured extras."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if str(key).lower() in SENSITIVE_LOG_KEYS:
                out[key] = "[REDACTED]"
            else:
                out[key] = _scrub(item)
        return out
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    """Emit one JSON object per log line to stdout."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": _utc_timestamp(),
            "level": record.levelname,
            "service": service_var.get() or "api",
            "message": record.getMessage(),
            "logger": record.name,
        }

        request_id = request_id_var.get()
        if request_id:
            payload["request_id"] = request_id

        trace_id = trace_id_var.get()
        if trace_id:
            payload["trace_id"] = trace_id

        route = route_var.get()
        if route:
            payload["route"] = route

        user_id = user_id_var.get()
        if user_id:
            payload["user_id"] = user_id

        # Structured extras attached via logger.info(..., extra={...})
        reserved = {
            "name",
            "msg",
            "args",
            "levelname",
            "levelno",
            "pathname",
            "filename",
            "module",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "created",
            "msecs",
            "relativeCreated",
            "thread",
            "threadName",
            "processName",
            "process",
            "message",
            "asctime",
            "taskName",
        }
        for key, value in record.__dict__.items():
            if key in reserved or key.startswith("_"):
                continue
            if key.lower() in SENSITIVE_LOG_KEYS:
                payload[key] = "[REDACTED]"
            else:
                payload[key] = _scrub(value)

        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(*, level: str = "INFO", service: str = "api") -> None:
    """Configure root logger for JSON stdout (idempotent-ish)."""
    service_var.set(service)
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level.upper())
    # Keep uvicorn access noise down; request completion is our access log.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str = "learningagent") -> logging.Logger:
    """Return a named logger."""
    return logging.getLogger(name)
