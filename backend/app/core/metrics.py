"""Minimal Prometheus HTTP metrics (T0.3).

Counters + latency histogram for HTTP QPS / latency / 5xx (04 §6.2).
"""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    labelnames=("method", "route", "status_code"),
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    labelnames=("method", "route", "status_code"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

HTTP_RESPONSES_5XX_TOTAL = Counter(
    "http_responses_5xx_total",
    "Count of HTTP 5xx responses",
    labelnames=("method", "route", "status_code", "error_code"),
)

METRICS_CONTENT_TYPE = CONTENT_TYPE_LATEST


def observe_request(
    *,
    method: str,
    route: str,
    status_code: int,
    latency_seconds: float,
    error_code: str | None = None,
) -> None:
    """Record one finished HTTP request."""
    status = str(status_code)
    HTTP_REQUESTS_TOTAL.labels(
        method=method,
        route=route,
        status_code=status,
    ).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(
        method=method,
        route=route,
        status_code=status,
    ).observe(latency_seconds)
    if status_code >= 500:
        HTTP_RESPONSES_5XX_TOTAL.labels(
            method=method,
            route=route,
            status_code=status,
            error_code=error_code or "UNKNOWN",
        ).inc()


def render_metrics() -> bytes:
    """Return Prometheus text exposition payload."""
    return generate_latest()
