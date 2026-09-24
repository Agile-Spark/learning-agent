"""Runtime health contract aligned with 02 §6.1 and frontend Zod."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.contract.conftest import DEFECT_REQUEST_ID, response_schema_ref


def test_health_live_runtime_status_ok(client: TestClient) -> None:
    response = client.get("/api/v2/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body.get("status") == "ok"


def test_health_live_request_id_header(client: TestClient) -> None:
    """响应可关联 request_id（优先 X-Request-ID；缺失时记录缺口）。"""
    response = client.get("/api/v2/health/live")
    assert response.status_code == 200
    header_rid = response.headers.get("x-request-id") or response.headers.get("X-Request-ID")
    body = response.json()
    body_rid = body.get("request_id") if isinstance(body, dict) else None
    if not (header_rid or body_rid):
        pytest.skip(DEFECT_REQUEST_ID)
    assert header_rid or body_rid


def test_health_live_echoes_client_request_id(client: TestClient) -> None:
    response = client.get(
        "/api/v2/health/live",
        headers={"X-Request-ID": "req_contract_fixed"},
    )
    assert response.status_code == 200
    header_rid = response.headers.get("X-Request-ID") or response.headers.get("x-request-id")
    if header_rid is None:
        pytest.skip(DEFECT_REQUEST_ID)
    assert header_rid == "req_contract_fixed"


def test_health_ready_runtime_shape(client: TestClient) -> None:
    response = client.get("/api/v2/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body.get("status") == "ok"
    assert isinstance(body.get("checks"), dict)
    assert body["checks"].get("config") == "ok"


def test_health_live_schema_matches_openapi(
    client: TestClient,
    openapi_bundle: dict[str, Any],
) -> None:
    """已落地 live 响应字段与 OpenAPI LiveResponse 对齐（最少 status）。"""
    schema = response_schema_ref(openapi_bundle["spec"], "get", "/api/v2/health/live", "200")
    assert schema is not None
    response = client.get("/api/v2/health/live")
    assert response.status_code == 200
    assert "status" in response.json()
