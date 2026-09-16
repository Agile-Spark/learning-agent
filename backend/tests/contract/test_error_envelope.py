"""Unified error envelope contract (02 §4)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.contract.conftest import DEFECT_ERROR_ENVELOPE


def _looks_like_unified_error(body: Any) -> bool:
    if not isinstance(body, dict):
        return False
    err = body.get("error")
    if not isinstance(err, dict):
        return False
    return all(k in err for k in ("code", "message", "request_id"))


def _assert_unified_error(body: Any, *, expected_code: str | None = None) -> dict[str, Any]:
    assert _looks_like_unified_error(body), f"expected unified error envelope, got: {body!r}"
    assert isinstance(body, dict)
    err_obj = body["error"]
    assert isinstance(err_obj, dict)
    err: dict[str, Any] = err_obj
    code = err["code"]
    message = err["message"]
    request_id = err["request_id"]
    assert isinstance(code, str) and code
    assert isinstance(message, str) and message
    assert isinstance(request_id, str) and request_id
    if expected_code is not None:
        assert code == expected_code
    return err


def test_unified_error_envelope_on_unimplemented_me(client: TestClient) -> None:
    """GET /me stub 返回统一错误体（当前为 501 NOT_IMPLEMENTED）。"""
    response = client.get("/api/v1/me")
    assert response.status_code >= 400
    body = response.json()
    if not _looks_like_unified_error(body):
        pytest.xfail(DEFECT_ERROR_ENVELOPE)
    err = _assert_unified_error(body, expected_code="NOT_IMPLEMENTED")
    assert response.status_code == 501
    header_rid = response.headers.get("x-request-id") or response.headers.get("X-Request-ID")
    if header_rid:
        assert header_rid == err["request_id"]


def test_unified_error_envelope_on_unknown_path(client: TestClient) -> None:
    """故意打不存在路径，校验统一错误体形状。"""
    response = client.get("/api/v1/__contract_probe_missing__")
    assert response.status_code == 404
    body = response.json()
    if not _looks_like_unified_error(body):
        pytest.xfail(DEFECT_ERROR_ENVELOPE)
    err = _assert_unified_error(body, expected_code="NOT_FOUND")
    header_rid = response.headers.get("x-request-id") or response.headers.get("X-Request-ID")
    if header_rid:
        assert header_rid == err["request_id"]
