from __future__ import annotations

from scripts.check_litellm_observability_baseline import inspect_baseline


def _metrics(*, attempts: int = 10, errors: int = 0) -> str:
    common = 'role="profile_chat",transport="litellm",model="unit"'
    completed = (
        f'llm_attempts_total{{{common},dispatch_state="response_started",'
        f'terminal_status="completed"}} {attempts - errors}'
    )
    upstream = (
        f'llm_attempts_total{{{common},dispatch_state="response_started",'
        f'terminal_status="upstream_error"}} {errors}'
    )
    return f"""
# HELP llm_attempts_total Provider attempts
# TYPE llm_attempts_total counter
{completed}
{upstream}
# HELP llm_errors_total Provider errors
# TYPE llm_errors_total counter
llm_errors_total{{{common},error_type="upstream_error"}} {errors}
# HELP llm_request_duration_seconds Provider latency
# TYPE llm_request_duration_seconds histogram
llm_request_duration_seconds_bucket{{{common},le="0.5"}} 4
llm_request_duration_seconds_bucket{{{common},le="1.0"}} 9
llm_request_duration_seconds_bucket{{{common},le="2.5"}} {attempts}
llm_request_duration_seconds_bucket{{{common},le="+Inf"}} {attempts}
llm_request_duration_seconds_count{{{common}}} {attempts}
llm_request_duration_seconds_sum{{{common}}} 8.0
# HELP llm_cost_usd_total Provider cost
# TYPE llm_cost_usd_total counter
llm_cost_usd_total{{{common},cost_type="reserved"}} 0.02
llm_cost_usd_total{{{common},cost_type="actual"}} 0.01
# HELP llm_tokens_total Provider tokens
# TYPE llm_tokens_total counter
llm_tokens_total{{{common},token_type="prompt"}} 100
llm_tokens_total{{{common},token_type="completion"}} 50
llm_tokens_total{{{common},token_type="total"}} 150
"""


def test_baseline_passes_with_sufficient_latency_and_error_evidence() -> None:
    result = inspect_baseline(_metrics(), min_attempts=10, p95_threshold_ms=2_500)

    assert result["ready"] is True
    assert result["latency_seconds"]["p50_seconds"] == 1.0
    assert result["latency_seconds"]["p95_seconds"] == 2.5
    assert result["tokens"] == {"prompt": 100.0, "completion": 50.0, "total": 150.0}
    assert result["cost_usd"] == {"reserved": 0.02, "actual": 0.01}


def test_baseline_fails_closed_for_latency_or_error_rate() -> None:
    result = inspect_baseline(
        _metrics(attempts=10, errors=2),
        error_rate_threshold=0.1,
        p95_threshold_ms=1_000,
    )

    assert result["ready"] is False
    assert result["checks"]["p95_latency"] is False
    assert result["checks"]["error_rate"] is False


def test_baseline_fails_closed_without_samples() -> None:
    result = inspect_baseline("# TYPE llm_attempts_total counter\n")

    assert result["ready"] is False
    assert result["checks"]["minimum_attempts"] is False
    assert result["checks"]["latency_samples"] is False
