"""API health and T0.2 error / OpenAPI smoke tests.

Contract suite under ``tests/contract/`` is owned by 明镜; keep this file light.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_live_returns_ok() -> None:
    response = client.get("/api/v2/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "X-Request-ID" in response.headers


def test_health_ready_returns_ok_with_skipped_db() -> None:
    response = client.get("/api/v2/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["config"] == "ok"
    assert body["checks"]["database"] == "skipped"
    assert body["checks"]["redis"] == "skipped"


def test_request_id_echoes_client_header() -> None:
    response = client.get(
        "/api/v2/health/live",
        headers={"X-Request-ID": "req_client_fixed"},
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req_client_fixed"


def test_me_requires_auth_returns_unified_error_body() -> None:
    response = client.get("/api/v2/me")
    assert response.status_code == 401
    body = response.json()
    assert set(body.keys()) == {"error"}
    err = body["error"]
    assert err["code"] == "UNAUTHENTICATED"
    assert "request_id" in err
    assert isinstance(err["details"], dict)
    assert response.headers["X-Request-ID"] == err["request_id"]


def test_openapi_contains_p0_paths_and_error_schema() -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    expected = [
        "/api/v2/health/live",
        "/api/v2/health/ready",
        "/api/v2/me",
        "/api/v2/me/profile",
        "/api/v2/me/points",
        "/api/v2/goals",
        "/api/v2/goals/{goal_id}",
        "/api/v2/classroom/threads/{thread_id}",
        "/api/v2/classroom/threads/{thread_id}/events",
        "/api/v2/practices/{practice_id}",
        "/api/v2/practices/{practice_id}/runs/{run_id}",
        "/api/v2/me/data-rights/requests/{request_id}",
        "/api/v2/me/data-rights/requests/{request_id}/download",
        "/api/v2/me/data-rights/export",
        "/api/v2/me/data-rights/deletion",
    ]
    for path in expected:
        assert path in paths, f"missing OpenAPI path: {path}"
    assert "post" in paths["/api/v2/me/data-rights/export"]
    assert paths["/api/v2/me/data-rights/export"]["post"]["responses"].get("202") is not None
    assert "post" in paths["/api/v2/me/data-rights/deletion"]
    assert "get" in paths["/api/v2/me/data-rights/requests/{request_id}/download"]
    assert "/api/v2/practices" in paths
    assert "post" in paths["/api/v2/practices"]
    assert "put" in paths["/api/v2/practices/{practice_id}/code"]
    assert "post" in paths["/api/v2/practices/{practice_id}/runs"]
    assert "get" in paths["/api/v2/me/practices"]
    assert (
        paths["/api/v2/practices/{practice_id}/runs"]["post"]["responses"].get("202")
        is not None
    )
    events = paths["/api/v2/classroom/threads/{thread_id}/events"]["get"]
    assert "text/event-stream" in events["responses"]["200"]["content"]

    components = schema["components"]["schemas"]
    assert "ErrorResponse" in components
    assert "ErrorCode" in components
    assert "NOT_IMPLEMENTED" in components["ErrorCode"]["enum"]
    assert "CSRF_FAILED" in components["ErrorCode"]["enum"]
    assert "DELETION_IN_PROGRESS" in components["ErrorCode"]["enum"]
    assert "completed" in components["DataRequestStatus"]["enum"]
    assert "DataRequestKind" in components
    assert "ROLE_REQUIRED" in components["ErrorCode"]["enum"]
    assert "/api/v2/auth/logout" in paths
    assert "/api/v2/auth/register" not in paths
    assert "/api/v2/auth/email-codes" in paths
    assert "/api/v2/auth/email-codes/verify" in paths
    assert "/api/v2/auth/login" in paths
    assert "/api/v2/me/profile/role" in paths
    assert "/api/v2/me/profile/chat/turns" in paths
    assert "/api/v2/me/profile/regenerate" in paths
    assert "put" in paths["/api/v2/me/profile/role"]
    assert "post" in paths["/api/v2/me/profile/chat/turns"]
    assert "post" in paths["/api/v2/me/profile/regenerate"]

    post_goals = paths["/api/v2/goals"]["post"]
    header_names = {
        p["name"].lower()
        for p in post_goals.get("parameters", [])
        if p.get("in") == "header"
    }
    assert "idempotency-key" in header_names
    assert "/api/v2/goals/{goal_id}/clarify" in paths
    clarify = paths["/api/v2/goals/{goal_id}/clarify"]["post"]
    clarify_headers = {
        p["name"].lower()
        for p in clarify.get("parameters", [])
        if p.get("in") == "header"
    }
    assert "idempotency-key" in clarify_headers
    assert "GoalClarifyRequest" in components
    assert "GoalClarifyResponse" in components
    assert "IDEMPOTENCY_CONFLICT" in components["ErrorCode"]["enum"]

    assert "/api/v2/goals/{goal_id}/diagnostic" in paths
    assert "get" in paths["/api/v2/goals/{goal_id}/diagnostic"]
    answers_path = "/api/v2/goals/{goal_id}/diagnostic/answers"
    assert answers_path in paths
    answers = paths[answers_path]["post"]
    answers_headers = {
        p["name"].lower()
        for p in answers.get("parameters", [])
        if p.get("in") == "header"
    }
    assert "idempotency-key" in answers_headers
    assert "DiagnosticSessionResponse" in components
    assert "DiagnosticAnswerRequest" in components
    assert "DiagnosticAnswerResponse" in components
    assert "CapabilitySummary" in components
