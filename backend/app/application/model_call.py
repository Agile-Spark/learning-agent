"""One model call plus at most one structure-repair call (灵枢 §3.2)."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from app.adapters.llm.factory import get_model_gateway
from app.adapters.llm.prompt_registry import policy_ref_for, prompt_ref_for
from app.application.fallback_policy import (
    FallbackAction,
    default_fallback_resolver,
)
from app.application.generation_gate import GenerationCancelled
from app.contracts.model_outputs import ContractRef
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.ports.model_gateway import ModelGateway, ModelRequest
from app.ports.model_transport import DispatchState

_PROJECTED_STREAM_ROLES = frozenset(
    {
        "profile_chat",
        "profile_summary",
        "diagnostic_followup",
        "syllabus_generate",
        "syllabus_optimize",
        "teaching_reply",
    }
)


logger = get_logger("learningagent.model_call")


def call_json_role(
    *,
    role: str,
    context: dict[str, Any],
    parse: Callable[[dict[str, Any]], Any] | None = None,
    contract_ref: ContractRef | None = None,
    timeout_ms: int,
    max_output_tokens: int,
    gateway: ModelGateway | None = None,
    settings: Settings | None = None,
    before_external_call: Callable[[], None] | None = None,
) -> Any:
    """Call ``role`` and parse. Repair once only for JSON/field validation."""
    cfg = settings or get_settings()
    model = gateway or get_model_gateway()
    mode = cfg.effective_model_gateway_mode
    policy = policy_ref_for(role, mode if mode in {"live", "fake", "recorded"} else "live")
    request_id = uuid4().hex
    started = time.perf_counter()
    try:
        try:
            if before_external_call is not None:
                before_external_call()
            first = _complete(
                model,
                role=role,
                context=context,
                policy=policy,
                timeout_ms=timeout_ms,
                max_output_tokens=max_output_tokens,
                max_cost_usd_per_request=cfg.model_max_cost_usd_per_request,
                contract_ref=contract_ref,
                request_id=request_id,
            )
        except AppError as exc:
            if contract_ref is None or exc.code not in {
                "MODEL_OUTPUT_INVALID",
                "MODEL_CONTRACT_MISMATCH",
            }:
                raise
            repair_decision = default_fallback_resolver.resolve_ref(
                "structured_output_recovery_v1",
                error_code=exc.code,
                dispatch_state=DispatchState.COMPLETED,
                attempt_count=1,
            )
            if repair_decision.action is not FallbackAction.REPAIR:
                raise
            repair_ctx = _repair_context(context, exc.code)
            if before_external_call is not None:
                before_external_call()
            try:
                second = _complete(
                    model,
                    role=role,
                    context=repair_ctx,
                    policy=policy,
                    timeout_ms=timeout_ms,
                    max_output_tokens=max_output_tokens,
                    max_cost_usd_per_request=cfg.model_max_cost_usd_per_request,
                    repair_reason=exc.code,
                    contract_ref=contract_ref,
                    fallback_model_policy_ref="structured_output_recovery_v1",
                    request_id=request_id,
                )
            except AppError as again:
                raise AppError(
                    code="MODEL_REPAIR_EXHAUSTED",
                    message="Model output repair failed",
                    status_code=502,
                    details={"role": role, "contract_ref": contract_ref.model_dump()},
                ) from again
            _reject_truncation(second, max_output_tokens)
            return _parse_payload(second, parse)
        _reject_truncation(first, max_output_tokens)
        return _parse_payload(first, parse)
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
    max_cost_usd_per_request: float | None,
    repair_reason: str | None = None,
    contract_ref: ContractRef | None = None,
    fallback_model_policy_ref: str | None = None,
    request_id: str,
) -> dict[str, Any]:
    from app.application.visible_stream import consume_model

    request_context = dict(context)
    if repair_reason:
        request_context["_repair_instruction"] = (
            "The previous output failed contract validation. Correct this issue "
            f"before returning the JSON object: {repair_reason}."
        )
    response = consume_model(
        model,
        ModelRequest(
            role=role,
            prompt_ref=prompt_ref_for(role),
            context=request_context,
            model_policy_ref=policy,
            timeout_ms=timeout_ms,
            max_output_tokens=max_output_tokens,
            max_retries=0,
            max_cost_usd_per_request=max_cost_usd_per_request,
            fallback_model_policy_ref=fallback_model_policy_ref,
            output_contract_ref=contract_ref,
            streaming_mode=(
                "validated_projection" if role in _PROJECTED_STREAM_ROLES else "disabled"
            ),
            request_id=request_id,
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


def _parse_payload(
    payload: dict[str, Any], parse: Callable[[dict[str, Any]], Any] | None
) -> Any:
    public = _public_payload(payload)
    return parse(public) if parse is not None else public


def _repair_context(context: dict[str, Any], reason: str) -> dict[str, Any]:
    return {
        **context,
        "untrusted": {
            **(context.get("untrusted") or {}),
            "repair_errors": [reason],
        },
    }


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
