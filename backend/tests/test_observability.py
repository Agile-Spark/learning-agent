"""T0.3 observability: request_id correlation, metrics, JSON log fields."""

from __future__ import annotations

import json
import logging
from io import StringIO

from fastapi.testclient import TestClient

from app.core.logging import JsonFormatter, configure_logging, request_id_var
from app.main import app

client = TestClient(app)


def test_response_includes_x_request_id() -> None:
    response = client.get("/api/v2/health/live")
    assert response.status_code == 200
    assert "X-Request-ID" in response.headers
    assert response.headers["X-Request-ID"].startswith("req_")


def test_incoming_x_request_id_is_echoed() -> None:
    rid = "req_t03_observability_fixed"
    response = client.get(
        "/api/v2/health/live",
        headers={"X-Request-ID": rid},
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == rid


def test_metrics_exposes_http_series_after_request() -> None:
    from app.core.metrics import observe_request

    live = client.get("/api/v2/health/live")
    assert live.status_code == 200

    observe_request(
        method="GET",
        route="GET /api/v2/synthetic",
        status_code=500,
        latency_seconds=0.01,
        error_code="INTERNAL_ERROR",
    )

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    body = metrics.text
    assert "http_requests_total" in body
    assert "http_request_duration_seconds" in body
    assert "http_responses_5xx_total" in body
    assert "health/live" in body


def test_metrics_not_in_openapi_schema() -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json().get("paths") or {}
    assert "/metrics" not in paths


def test_json_formatter_includes_contract_fields() -> None:
    configure_logging(level="INFO", service="api")
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    log = logging.getLogger("learningagent.test_json")
    log.handlers.clear()
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False

    token = request_id_var.set("req_formatter_test")
    try:
        log.info(
            "request_completed",
            extra={
                "route": "GET /api/v2/health/live",
                "latency_ms": 1.5,
                "status_code": 200,
            },
        )
    finally:
        request_id_var.reset(token)

    line = stream.getvalue().strip().splitlines()[-1]
    payload = json.loads(line)
    assert payload["timestamp"]
    assert payload["level"] == "INFO"
    assert payload["service"] == "api"
    assert payload["request_id"] == "req_formatter_test"
    assert payload["route"] == "GET /api/v2/health/live"
    assert payload["latency_ms"] == 1.5
