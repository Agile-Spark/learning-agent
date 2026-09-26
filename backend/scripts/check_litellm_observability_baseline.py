"""Evaluate a captured Prometheus payload as a local dev LLM baseline."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from prometheus_client.parser import text_string_to_metric_families


def inspect_baseline(
    payload: str,
    *,
    transport: str = "litellm",
    p95_threshold_ms: float = 30_000.0,
    error_rate_threshold: float = 0.05,
    min_attempts: int = 1,
) -> dict[str, Any]:
    """Return a fail-closed latency, error and cost baseline evaluation."""
    if p95_threshold_ms < 0:
        raise ValueError("p95 threshold must be non-negative")
    if not 0 <= error_rate_threshold <= 1:
        raise ValueError("error rate threshold must be between 0 and 1")
    if min_attempts < 1:
        raise ValueError("min attempts must be positive")

    try:
        samples = [
            sample
            for family in text_string_to_metric_families(payload)
            for sample in family.samples
        ]
    except (TypeError, ValueError) as exc:
        return {
            "ready": False,
            "reason": "metrics_parse_error",
            "error_type": type(exc).__name__,
        }

    attempts = _sum_samples(
        samples,
        metric_name="llm_attempts_total",
        transport=transport,
    )
    errors = _sum_samples(
        samples,
        metric_name="llm_errors_total",
        transport=transport,
    )
    cost_actual = _sum_samples(
        samples,
        metric_name="llm_cost_usd_total",
        transport=transport,
        cost_type="actual",
    )
    cost_reserved = _sum_samples(
        samples,
        metric_name="llm_cost_usd_total",
        transport=transport,
        cost_type="reserved",
    )
    tokens = {
        token_type: _sum_samples(
            samples,
            metric_name="llm_tokens_total",
            transport=transport,
            token_type=token_type,
        )
        for token_type in ("prompt", "completion", "total")
    }
    histogram = _histogram_quantiles(samples, transport=transport)
    error_rate = errors / attempts if attempts else None
    p95_seconds = histogram["p95_seconds"]
    p95_latency = (
        p95_seconds is not None and p95_seconds * 1000 <= p95_threshold_ms
    )
    latency_count = int(histogram["count"] or 0)
    checks = {
        "minimum_attempts": attempts >= min_attempts,
        "p95_latency": p95_latency,
        "error_rate": error_rate is not None and error_rate <= error_rate_threshold,
        "latency_samples": latency_count >= min_attempts,
    }
    return {
        "ready": all(checks.values()),
        "transport": transport,
        "attempts": attempts,
        "errors": errors,
        "error_rate": error_rate,
        "tokens": tokens,
        "cost_usd": {
            "reserved": cost_reserved,
            "actual": cost_actual,
        },
        "latency_seconds": histogram,
        "thresholds": {
            "p95_latency_ms": p95_threshold_ms,
            "error_rate": error_rate_threshold,
            "min_attempts": min_attempts,
        },
        "checks": checks,
    }


def _sum_samples(
    samples: Iterable[Any],
    *,
    metric_name: str,
    transport: str,
    **labels: str,
) -> float:
    total = 0.0
    for sample in samples:
        if sample.name != metric_name or sample.labels.get("transport") != transport:
            continue
        if any(sample.labels.get(name) != value for name, value in labels.items()):
            continue
        total += float(sample.value)
    return total


def _histogram_quantiles(
    samples: Iterable[Any],
    *,
    transport: str,
) -> dict[str, float | int | None]:
    buckets: dict[float, float] = defaultdict(float)
    count = 0.0
    for sample in samples:
        if sample.name == "llm_request_duration_seconds_bucket":
            if sample.labels.get("transport") != transport:
                continue
            try:
                upper_bound = float(sample.labels["le"])
            except (KeyError, ValueError):
                continue
            buckets[upper_bound] += float(sample.value)
        elif sample.name == "llm_request_duration_seconds_count":
            if sample.labels.get("transport") == transport:
                count += float(sample.value)
    if count <= 0 or not buckets:
        return {"count": 0, "p50_seconds": None, "p95_seconds": None}
    ordered = sorted(buckets.items())
    return {
        "count": int(count),
        "p50_seconds": _histogram_quantile(ordered, count, 0.50),
        "p95_seconds": _histogram_quantile(ordered, count, 0.95),
    }


def _histogram_quantile(
    buckets: list[tuple[float, float]],
    count: float,
    quantile: float,
) -> float | None:
    target = count * quantile
    for upper_bound, bucket_count in buckets:
        if bucket_count >= target:
            return upper_bound
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metrics", type=Path)
    parser.add_argument("--transport", default="litellm")
    parser.add_argument("--p95-threshold-ms", type=float, default=30_000.0)
    parser.add_argument("--error-rate-threshold", type=float, default=0.05)
    parser.add_argument("--min-attempts", type=int, default=1)
    args = parser.parse_args(argv)
    try:
        payload = args.metrics.read_text(encoding="utf-8")
        result = inspect_baseline(
            payload,
            transport=args.transport,
            p95_threshold_ms=args.p95_threshold_ms,
            error_rate_threshold=args.error_rate_threshold,
            min_attempts=args.min_attempts,
        )
    except (OSError, ValueError) as exc:
        result = {"ready": False, "reason": type(exc).__name__}
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result.get("ready") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
