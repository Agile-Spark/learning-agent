"""Shared fixtures for OpenAPI / HTTP contract tests (T0.2)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from app.main import app

# Prefer repo-exported OpenAPI (玄武 T0.2 交付物); fallback to runtime /openapi.json.
OPENAPI_YAML_PATH = Path(__file__).resolve().parents[2] / "openapi" / "openapi.yaml"

# Paths that must eventually appear in the frozen contract (02 §6–§7).
FROZEN_OPERATIONS: list[tuple[str, str]] = [
    ("get", "/api/v1/health/live"),
    ("get", "/api/v1/health/ready"),
    ("get", "/api/v1/me"),
    ("get", "/api/v1/me/profile"),
    ("put", "/api/v1/me/profile/role"),
    ("post", "/api/v1/me/profile/chat/turns"),
    ("post", "/api/v1/me/profile/confirm"),
    ("post", "/api/v1/me/profile/regenerate"),
    ("get", "/api/v1/me/points"),
    ("get", "/api/v1/me/mastery"),
    ("post", "/api/v1/goals"),
    ("get", "/api/v1/goals"),
    ("get", "/api/v1/goals/{goal_id}"),
    ("post", "/api/v1/goals/{goal_id}/clarify"),
    ("get", "/api/v1/goals/{goal_id}/diagnostic"),
    ("post", "/api/v1/goals/{goal_id}/diagnostic/answers"),
    ("get", "/api/v1/goals/{goal_id}/plan"),
    ("post", "/api/v1/goals/{goal_id}/plan/confirm"),
    ("post", "/api/v1/goals/{goal_id}/plan/revise"),
    ("get", "/api/v1/courses"),
    ("get", "/api/v1/courses/{course_version_id}"),
    ("post", "/api/v1/goals/{goal_id}/classroom/thread"),
    ("get", "/api/v1/classroom/threads/{thread_id}"),
    ("get", "/api/v1/classroom/threads/{thread_id}/history"),
    ("post", "/api/v1/classroom/threads/{thread_id}/turns"),
    ("post", "/api/v1/classroom/threads/{thread_id}/actions/help"),
    ("get", "/api/v1/classroom/threads/{thread_id}/events"),
    ("post", "/api/v1/practices"),
    ("get", "/api/v1/practices/{practice_id}"),
    ("put", "/api/v1/practices/{practice_id}/code"),
    ("post", "/api/v1/practices/{practice_id}/runs"),
    ("get", "/api/v1/practices/{practice_id}/runs/{run_id}"),
    ("get", "/api/v1/me/practices"),
    ("get", "/api/v1/goals/{goal_id}/project"),
    ("post", "/api/v1/goals/{goal_id}/project/stages/{stage_id}/submit"),
    ("get", "/api/v1/me/badges"),
]

# Landed in T0.1 router — hard-assert against any OpenAPI source.
LANDED_OPERATIONS: frozenset[tuple[str, str]] = frozenset(
    {
        ("get", "/api/v1/health/live"),
        ("get", "/api/v1/health/ready"),
    }
)

DEFECT_OPENAPI_FILE = (
    "DEFECT-T0.2-01（阻断）: 仓库缺少 backend/openapi/openapi.yaml；"
    "当前仅能从 FastAPI 运行时 /openapi.json 取已挂载路由。玄武需导出冻结契约文件。"
)
DEFECT_ERROR_ENVELOPE = (
    "DEFECT-T0.2-02（阻断）: 统一错误体未落地（app/core/errors.py 仍为 stub；"
    "404 返回 FastAPI 默认 {detail}）。玄武需实现 error.code / message / request_id。"
)
DEFECT_REQUEST_ID = (
    "DEFECT-T0.2-03（非阻断·T0.2）: 响应尚未携带 request_id（中间件未挂）。"
    "架构 02 §2 要求所有响应带 request_id；可在 T0.2+/T1 补齐。"
)


def _normalize_path_template(path: str) -> str:
    """Normalize OpenAPI / FastAPI path templates for comparison."""
    # FastAPI may emit {thread_id}; architecture uses the same. Strip trailing slash.
    return path.rstrip("/") or "/"


def path_in_spec(spec: dict[str, Any], method: str, path: str) -> bool:
    """Return True if method+path (or equivalent template) exists in OpenAPI paths."""
    paths = spec.get("paths") or {}
    wanted = _normalize_path_template(path)
    method_l = method.lower()
    for raw_path, item in paths.items():
        if not isinstance(item, dict):
            continue
        if _normalize_path_template(raw_path) != wanted:
            # Allow matching by replacing single-segment param names.
            if not _templates_equivalent(raw_path, wanted):
                continue
        if method_l in {k.lower() for k in item if not k.startswith("x-")}:
            return True
    return False


def _templates_equivalent(a: str, b: str) -> bool:
    """Treat /x/{a}/y and /x/{b}/y as the same template shape."""
    sa = _normalize_path_template(a).split("/")
    sb = _normalize_path_template(b).split("/")
    if len(sa) != len(sb):
        return False
    for left, right in zip(sa, sb, strict=True):
        left_param = left.startswith("{") and left.endswith("}")
        right_param = right.startswith("{") and right.endswith("}")
        if left_param and right_param:
            continue
        if left != right:
            return False
    return True


def response_schema_ref(spec: dict[str, Any], method: str, path: str, status: str = "200") -> Any:
    """Return response content schema for an operation, if present."""
    paths = spec.get("paths") or {}
    for raw_path, item in paths.items():
        if not isinstance(item, dict):
            continue
        if not (
            _normalize_path_template(raw_path) == _normalize_path_template(path)
            or _templates_equivalent(raw_path, path)
        ):
            continue
        op = item.get(method.lower()) or item.get(method.upper())
        if not isinstance(op, dict):
            continue
        responses = op.get("responses") or {}
        resp = responses.get(str(status))
        if not isinstance(resp, dict):
            return None
        content = resp.get("content") or {}
        app_json = content.get("application/json") or {}
        return app_json.get("schema")
    return None


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(scope="session")
def openapi_bundle(client: TestClient) -> dict[str, Any]:
    """Load OpenAPI document: file first, else runtime export.

    Returns:
        source: ``file`` | ``runtime``
        spec: parsed OpenAPI dict
        file_path: Path or None
        blocking_gaps: list of defect ids for the handoff report
    """
    blocking_gaps: list[str] = []
    if OPENAPI_YAML_PATH.is_file():
        text = OPENAPI_YAML_PATH.read_text(encoding="utf-8")
        spec = yaml.safe_load(text)
        if not isinstance(spec, dict):
            pytest.fail(f"OpenAPI file is not a mapping: {OPENAPI_YAML_PATH}")
        return {
            "source": "file",
            "spec": spec,
            "file_path": OPENAPI_YAML_PATH,
            "blocking_gaps": blocking_gaps,
        }

    blocking_gaps.append("DEFECT-T0.2-01")
    response = client.get("/openapi.json")
    assert response.status_code == 200, "runtime /openapi.json must be available"
    spec = response.json()
    assert isinstance(spec, dict)
    # Soft note: allow local inspection of exported JSON under tmp if needed by CI later.
    _ = json.dumps(spec)
    return {
        "source": "runtime",
        "spec": spec,
        "file_path": None,
        "blocking_gaps": blocking_gaps,
        "gap_message": DEFECT_OPENAPI_FILE,
    }
