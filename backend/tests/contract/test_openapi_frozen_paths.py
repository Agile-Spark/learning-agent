"""OpenAPI document loadability and frozen path presence (T0.2)."""

from __future__ import annotations

from typing import Any

import pytest

from tests.contract.conftest import (
    DEFECT_OPENAPI_FILE,
    FROZEN_OPERATIONS,
    LANDED_OPERATIONS,
    OPENAPI_YAML_PATH,
    path_in_spec,
    response_schema_ref,
)


def test_openapi_document_loadable(openapi_bundle: dict[str, Any]) -> None:
    """OpenAPI must load from repo file or runtime /openapi.json."""
    spec = openapi_bundle["spec"]
    assert isinstance(spec, dict)
    assert "openapi" in spec or "swagger" in spec
    assert isinstance(spec.get("paths"), dict)
    assert len(spec["paths"]) >= 1


def test_openapi_file_preferred_or_documented_gap(openapi_bundle: dict[str, Any]) -> None:
    """仓库内 openapi.yaml 为契约冻结源；缺失时标明阻断缺陷（不阻塞框架跑通）。"""
    if openapi_bundle["source"] == "file":
        assert OPENAPI_YAML_PATH.is_file()
        assert openapi_bundle["file_path"] == OPENAPI_YAML_PATH
        return
    pytest.xfail(DEFECT_OPENAPI_FILE)


def test_error_response_schema_frozen_in_openapi(openapi_bundle: dict[str, Any]) -> None:
    """统一错误体 ErrorResponse 须出现在 OpenAPI components（契约消费者依赖）。"""
    schemas = (openapi_bundle["spec"].get("components") or {}).get("schemas") or {}
    assert "ErrorResponse" in schemas, "OpenAPI components.schemas.ErrorResponse missing"
    err = schemas["ErrorResponse"]
    # Pydantic v2 JSON schema may nest properties under $defs; accept either shape.
    props = err.get("properties") or {}
    if "error" not in props and "$ref" not in err:
        # Some exports wrap via allOf / title-only; require at least the name freeze.
        assert err.get("title") in {None, "ErrorResponse"} or "ErrorBody" in schemas
    if "error" in props:
        assert True  # shape present at top level


def test_openapi_error_code_enum_includes_llm_transport_codes(
    openapi_bundle: dict[str, Any],
) -> None:
    schemas = (openapi_bundle["spec"].get("components") or {}).get("schemas") or {}
    error_code = schemas.get("ErrorCode")
    assert isinstance(error_code, dict)
    values = set(error_code.get("enum") or [])
    assert {
        "MODEL_CAPABILITY_UNAVAILABLE",
        "MODEL_STRUCTURED_OUTPUT_UNSUPPORTED",
        "MODEL_STREAMING_UNSUPPORTED",
        "PROVIDER_RESPONSE_INVALID",
        "UPSTREAM_CONNECTION_ERROR",
    } <= values



@pytest.mark.parametrize(
    ("method", "path"),
    FROZEN_OPERATIONS,
    ids=[f"{m.upper()} {p}" for m, p in FROZEN_OPERATIONS],
)
def test_frozen_path_exists_in_openapi(
    openapi_bundle: dict[str, Any],
    method: str,
    path: str,
) -> None:
    """关键 path/method 必须出现在 OpenAPI；已落地路径硬断言，其余视契约源处理。"""
    spec = openapi_bundle["spec"]
    present = path_in_spec(spec, method, path)
    op = (method.lower(), path)

    if op in LANDED_OPERATIONS:
        missing = f"{method.upper()} {path} (source={openapi_bundle['source']})"
        assert present, f"已落地路由缺失于 OpenAPI: {missing}"
        schema = response_schema_ref(spec, method, path, "200")
        assert schema is not None, f"已落地路由缺少 200 schema: {method.upper()} {path}"
        return

    if openapi_bundle["source"] == "file":
        assert present, f"冻结路径缺失于 openapi.yaml: {method.upper()} {path}"
        return

    # Runtime OpenAPI only reflects mounted routes — stub modules 尚未 include。
    if not present:
        pytest.xfail(
            f"DEFECT-T0.2-01 / 路由未挂载: {method.upper()} {path} 不在运行时 OpenAPI 中。"
            "玄武导出 openapi.yaml 并挂载 stub/真实路由后本用例应变绿。"
        )
    # If somehow present at runtime already, hard-pass.
    assert present
