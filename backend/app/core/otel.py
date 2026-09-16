"""OpenTelemetry placeholder (Console / OTLP HTTP). Can be fully disabled.

trace_id ↔ request_id association (T0.3):
- ``request_id`` is the product correlation id (header ``X-Request-ID`` or
  generated ``req_<hex>``). It is always present on request logs and the
  response header.
- When OTEL is enabled, each request creates a server span and sets attribute
  ``learningagent.request_id`` so Trace backends can join on the same value
  as logs. Baggage key ``request_id`` is set for future Worker propagation.
- Log field ``trace_id`` is the W3C TraceId hex from the active span context
  when OTEL is on; when OTEL is off, ``trace_id`` is omitted from logs.
- Do not invent a fake trace_id when tracing is disabled — omit the field.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from opentelemetry.trace import Span, Tracer

logger = logging.getLogger("learningagent.otel")

_tracer: Tracer | None = None
_enabled = False


def setup_otel(
    *,
    enabled: bool,
    service_name: str,
    exporter: str = "none",
    endpoint: str | None = None,
    sample_ratio: float = 1.0,
) -> None:
    """Configure TracerProvider. Safe no-op when ``enabled`` is False."""
    global _tracer, _enabled

    if not enabled:
        _enabled = False
        _tracer = None
        logger.info("otel_disabled", extra={"otel_exporter": "none"})
        return

    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
    from opentelemetry.sdk.trace.sampling import ParentBasedTraceIdRatio

    resource = Resource.create({"service.name": service_name})
    ratio = max(0.0, min(1.0, sample_ratio))
    provider = TracerProvider(
        resource=resource,
        sampler=ParentBasedTraceIdRatio(ratio),
    )

    exporter_name = (exporter or "none").lower()
    if exporter_name == "console":
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    elif exporter_name == "otlp":
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )

        kwargs: dict[str, Any] = {}
        if endpoint:
            kwargs["endpoint"] = endpoint
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(**kwargs)))
    elif exporter_name in {"none", "off", ""}:
        # Provider exists so spans get valid in-process trace_ids; nothing exported.
        pass
    else:
        logger.warning(
            "otel_unknown_exporter",
            extra={"otel_exporter": exporter_name},
        )

    trace.set_tracer_provider(provider)
    _tracer = trace.get_tracer("learningagent.api", "0.1.0")
    _enabled = True
    logger.info(
        "otel_enabled",
        extra={
            "otel_exporter": exporter_name,
            "otel_sample_ratio": ratio,
        },
    )


def is_otel_enabled() -> bool:
    return _enabled


@contextmanager
def request_span(*, method: str, route: str, request_id: str) -> Iterator[Span | None]:
    """Yield a current server span linked to ``request_id``, or None if disabled."""
    if not _enabled or _tracer is None:
        yield None
        return

    from opentelemetry import baggage, context
    from opentelemetry.trace import SpanKind

    token = context.attach(baggage.set_baggage("request_id", request_id))
    try:
        with _tracer.start_as_current_span(
            f"{method} {route}",
            kind=SpanKind.SERVER,
            attributes={
                "http.method": method,
                "http.route": route,
                "learningagent.request_id": request_id,
            },
            end_on_exit=False,
        ) as span:
            try:
                yield span
            finally:
                span.end()
    finally:
        context.detach(token)


def current_trace_id_hex() -> str | None:
    """Return active W3C trace id hex, or None if invalid / disabled."""
    if not _enabled:
        return None
    from opentelemetry import trace

    span = trace.get_current_span()
    ctx = span.get_span_context()
    if not ctx or not ctx.is_valid:
        return None
    return format(ctx.trace_id, "032x")


def finalize_span(
    span: Span | None,
    *,
    status_code: int,
    error_code: str | None,
) -> None:
    if span is None:
        return
    from opentelemetry.trace import Status, StatusCode

    span.set_attribute("http.status_code", status_code)
    if error_code:
        span.set_attribute("learningagent.error_code", error_code)
    if status_code >= 500:
        span.set_status(Status(StatusCode.ERROR))
    else:
        span.set_status(Status(StatusCode.OK))
