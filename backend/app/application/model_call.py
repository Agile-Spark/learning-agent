"""One model call plus at most one structure-repair call (灵枢 §3.2)."""

from __future__ import annotations

import time
from typing import Any

from app.adapters.llm.factory import get_model_gateway
from app.adapters.llm.prompt_registry import policy_ref_for, prompt_ref_for
from app.application.generation_gate import GenerationCancelled
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.domain.plan.syllabus_v1 import ContractError
from app.ports.model_gateway import ModelGateway, ModelRequest

logger = get_logger("learningagent.model_call")

_REPAIRABLE = frozenset(
    {
        "schema",
        "extra_fields",
        "empty_or_length",
        "incomplete",
        "locale",
    }
)


def call_json_role(
    *,
    role: str,
    context: dict[str, Any],
    parse: Any,
    timeout_ms: int,
    max_output_tokens: int,
    gateway: ModelGateway | None = None,
    settings: Settings | None = None,
) -> Any:
    """Call ``role`` and parse. Repair once only for JSON/field validation."""
    cfg = settings or get_settings()
    model = gateway or get_model_gateway()
    mode = cfg.effective_model_gateway_mode
    policy = policy_ref_for(role, mode if mode in {"live", "fake", "recorded"} else "live")
    started = time.perf_counter()
    try:
        first = _complete(
            model,
            role=role,
            context=context,
            policy=policy,
            timeout_ms=timeout_ms,
            max_output_tokens=max_output_tokens,
        )
        _reject_truncation(first, max_output_tokens)
        try:
            parsed = parse(_public_payload(first))
        except ContractError as exc:
            if exc.reason not in _REPAIRABLE:
                raise _rejected(exc) from exc
            repair_ctx = {
                **context,
                "untrusted": {
                    **(context.get("untrusted") or {}),
                    "repair_errors": [exc.reason],
                },
            }
            second = _complete(
                model,
                role=role,
                context=repair_ctx,
                policy=policy,
                timeout_ms=timeout_ms,
                max_output_tokens=max_output_tokens,
            )
            _reject_truncation(second, max_output_tokens)
            try:
                parsed = parse(_public_payload(second))
            except ContractError as again:
                raise _rejected(again) from again
        return parsed
    except GenerationCancelled:
        raise
    except AppError:
        raise
    finally:
        logger.info(
            "model_role_call",
            extra={
                "role": role,
                "prompt_ref": f"{role}@{prompt_ref_for(role).version}",
                "latency_ms": int((time.perf_counter() - started) * 1000),
            },
        )


def _complete(
    model: ModelGateway,
    *,
    role: str,
    context: dict[str, Any],
    policy: str,
    timeout_ms: int,
    max_output_tokens: int,
) -> dict[str, Any]:
    from app.application.visible_stream import consume_model

    response = consume_model(
        model,
        ModelRequest(
            role=role,
            prompt_ref=prompt_ref_for(role),
            context=context,
            model_policy_ref=policy,
            timeout_ms=timeout_ms,
            max_output_tokens=max_output_tokens,
            max_retries=0,
            fallback_model_policy_ref=None,
        ),
    )
    structured = response.structured
    if not isinstance(structured, dict) or not structured:
        raise AppError(
            code="UPSTREAM_MODEL_ERROR",
            message="Model returned an empty body",
            status_code=502,
            details={"reason": "upstream", "role": role},
        )
    usage = response.usage
    if usage is not None and usage.completion_tokens >= max_output_tokens > 0:
        raise AppError(
            code="MODEL_OUTPUT_REJECTED",
            message="Model output was truncated",
            status_code=502,
            details={"reason": "truncated", "role": role},
        )
    structured = dict(structured)
    structured["_usage"] = usage.to_dict() if usage is not None else {}
    return structured


def _reject_truncation(payload: dict[str, Any], max_output_tokens: int) -> None:
    usage = payload.get("_usage") or {}
    tokens = int(usage.get("completion_tokens") or 0)
    if max_output_tokens and tokens >= max_output_tokens:
        raise AppError(
            code="MODEL_OUTPUT_REJECTED",
            message="Model output was truncated",
            status_code=502,
            details={"reason": "truncated"},
        )


def _public_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key != "_usage"}


def _rejected(exc: ContractError) -> AppError:
    code = "MODEL_OUTPUT_REJECTED"
    return AppError(
        code=code,
        message="Model output was rejected",
        status_code=502,
        details={"reason": exc.reason},
    )
