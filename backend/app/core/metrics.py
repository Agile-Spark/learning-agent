"""Minimal Prometheus HTTP metrics (T0.3).

Counters + latency histogram for HTTP QPS / latency / 5xx (04 §6.2).
"""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.ports.model_transport import AttemptMeta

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

# Redis dual-domain faults (OPS M6 / DRILL-F2a·b). Labels: N|S — never a single redis_down.
REDIS_FAULT_EVENTS_TOTAL = Counter(
    "redis_fault_events_total",
    "Redis fault-domain events (notify miss vs session store fail)",
    labelnames=("redis_fault_domain", "reason"),
)

# MAP drill faults (IMP-15／16／17). Orthogonal to redis_fault_*.
DRILL_FAULT_EVENTS_TOTAL = Counter(
    "drill_fault_events_total",
    "MAP drill fault injection events "
    "(accept_precommit|help_reply|ckpt_write|"
    "accept_postcommit_lost|journal_write|worker_crash|"
    "sse_disconnect|ckpt_incompat|stop_race)",
    labelnames=("drill_fault_scene", "drill_id", "reason"),
)

# Classroom admit rejects (M7／IMP-18a). Labels: v2_thread|execution_commands.
ADMIT_REJECTED_TOTAL = Counter(
    "admit_rejected_total",
    "Classroom admit-gate rejections (rollback／drain mode)",
    labelnames=("admit_gate",),
)

LLM_ATTEMPTS_TOTAL = Counter(
    "llm_attempts_total",
    "Provider model attempts by terminal dispatch state",
    labelnames=("role", "transport", "model", "dispatch_state", "terminal_status"),
)

LLM_TOKENS_TOTAL = Counter(
    "llm_tokens_total",
    "Provider model tokens reported by usage type",
    labelnames=("role", "transport", "model", "token_type"),
)

LLM_COST_USD_TOTAL = Counter(
    "llm_cost_usd_total",
    "Provider model cost reservations and settlements in USD",
    labelnames=("role", "transport", "model", "cost_type"),
)

LLM_REQUEST_DURATION_SECONDS = Histogram(
    "llm_request_duration_seconds",
    "Provider model request duration by terminal attempt",
    labelnames=("role", "transport", "model"),
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
)

LLM_ERRORS_TOTAL = Counter(
    "llm_errors_total",
    "Provider model attempts ending in a non-success terminal state",
    labelnames=("role", "transport", "model", "error_type"),
)

METRICS_CONTENT_TYPE = CONTENT_TYPE_LATEST


def observe_redis_fault(*, domain: str, reason: str) -> None:
    """Increment scrapable ``redis_fault_domain=N|S`` counter."""
    REDIS_FAULT_EVENTS_TOTAL.labels(
        redis_fault_domain=domain,
        reason=reason,
    ).inc()


def observe_drill_fault(*, scene: str, drill_id: str, reason: str) -> None:
    """Increment scrapable ``drill_fault_scene``／``drill_id`` counter."""
    DRILL_FAULT_EVENTS_TOTAL.labels(
        drill_fault_scene=scene,
        drill_id=drill_id,
        reason=reason,
    ).inc()


def observe_admit_rejected(*, admit_gate: str) -> None:
    """Increment scrapable ``admit_gate=v2_thread|execution_commands`` counter."""
    ADMIT_REJECTED_TOTAL.labels(admit_gate=admit_gate).inc()


def observe_model_attempt(
    *,
    role: str,
    attempt: AttemptMeta,
    latency_seconds: float | None = None,
) -> None:
    """Record safe, low-cardinality model attempt and usage metrics."""

    labels = {
        "role": role,
        "transport": attempt.transport,
        "model": attempt.model,
        "dispatch_state": attempt.dispatch_state,
        "terminal_status": attempt.terminal_status,
    }
    LLM_ATTEMPTS_TOTAL.labels(**labels).inc()
    request_labels = {
        "role": role,
        "transport": attempt.transport,
        "model": attempt.model,
    }
    if latency_seconds is not None:
        LLM_REQUEST_DURATION_SECONDS.labels(**request_labels).observe(latency_seconds)
    if attempt.terminal_status != "completed":
        LLM_ERRORS_TOTAL.labels(
            error_type=attempt.terminal_status,
            **request_labels,
        ).inc()
    if attempt.usage is not None:
        LLM_TOKENS_TOTAL.labels(token_type="prompt", **request_labels).inc(
            attempt.usage.prompt_tokens
        )
        LLM_TOKENS_TOTAL.labels(token_type="completion", **request_labels).inc(
            attempt.usage.completion_tokens
        )
        LLM_TOKENS_TOTAL.labels(token_type="total", **request_labels).inc(
            attempt.usage.total_tokens
        )
    if attempt.cost_reserved is not None:
        LLM_COST_USD_TOTAL.labels(cost_type="reserved", **request_labels).inc(
            float(attempt.cost_reserved)
        )
    if attempt.cost_actual is not None:
        LLM_COST_USD_TOTAL.labels(cost_type="actual", **request_labels).inc(
            float(attempt.cost_actual)
        )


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
