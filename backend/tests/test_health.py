"""API health and T0.2 error / OpenAPI smoke tests.

Contract suite under ``tests/contract/`` is owned by 明镜; keep this file light.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_live_returns_ok() -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "X-Request-ID" in response.headers


def test_health_ready_returns_ok_with_skipped_db() -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["config"] == "ok"
    assert body["checks"]["database"] == "skipped"


def test_request_id_echoes_client_header() -> None:
    response = client.get(
        "/api/v1/health/live",
        headers={"X-Request-ID": "req_client_fixed"},
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req_client_fixed"


def test_stub_me_returns_unified_error_body() -> None:
    response = client.get("/api/v1/me")
    assert response.status_code == 501
    body = response.json()
    assert set(body.keys()) == {"error"}
    err = body["error"]
    assert err["code"] == "NOT_IMPLEMENTED"
    assert "request_id" in err
    assert isinstance(err["details"], dict)
    assert response.headers["X-Request-ID"] == err["request_id"]


def test_openapi_contains_p0_paths_and_error_schema() -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    expected = [
        "/api/v1/health/live",
        "/api/v1/health/ready",
        "/api/v1/me",
        "/api/v1/me/profile",
        "/api/v1/me/points",
        "/api/v1/goals",
        "/api/v1/goals/{goal_id}",
        "/api/v1/classroom/threads/{thread_id}",
        "/api/v1/classroom/threads/{thread_id}/events",
        "/api/v1/practices/{practice_id}",
        "/api/v1/me/data-requests/{request_id}",
    ]
    for path in expected:
        assert path in paths, f"missing OpenAPI path: {path}"

    events = paths["/api/v1/classroom/threads/{thread_id}/events"]["get"]
    assert "text/event-stream" in events["responses"]["200"]["content"]

    components = schema["components"]["schemas"]
    assert "ErrorResponse" in components
    assert "ErrorCode" in components
    assert "NOT_IMPLEMENTED" in components["ErrorCode"]["enum"]

    post_goals = paths["/api/v1/goals"]["post"]
    header_names = {
        p["name"].lower()
        for p in post_goals.get("parameters", [])
        if p.get("in") == "header"
    }
    assert "idempotency-key" in header_names
