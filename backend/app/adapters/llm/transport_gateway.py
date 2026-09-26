"""Contract-aware ModelGateway backed by the provider transport port."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.adapters.llm.contract_validation import (
    compile_response_format_if_requested,
    validate_response_if_requested,
)
from app.adapters.llm.prompt_registry import system_prompt_for
from app.application.model_budget import (
    BudgetRecord,
    CostRates,
    ModelBudgetExceeded,
    RequestBudgetLedger,
)
from app.contracts.model_outputs import ProviderCapabilities
from app.core.config import Settings, get_settings, is_placeholder_secret
from app.core.errors import AppError
from app.core.metrics import observe_model_attempt
from app.ports.attempt_ledger import AttemptLedger, AttemptRecord
from app.ports.model_capabilities import (
    CapabilitySnapshotStore,
    CapabilitySnapshotUnavailable,
    endpoint_fingerprint,
)
from app.ports.model_gateway import ModelGateway, ModelRequest, ModelResponse, TokenUsage
from app.ports.model_transport import (
    AttemptMeta,
    DispatchState,
    ModelTransport,
    ProviderRequest,
    ProviderTransportError,
)

logger = logging.getLogger("learningagent.llm.transport_gateway")


class TransportModelGateway(ModelGateway):
    """Use one injected ModelTransport while keeping contract validation in the Gateway."""

    def __init__(
        self,
        *,
        transport: ModelTransport,
        settings: Settings | None = None,
        attempt_ledger: AttemptLedger | None = None,
        capability_store: CapabilitySnapshotStore | None = None,
        capability_evidence_version: str = "probe-v1",
        budget_ledger: RequestBudgetLedger | None = None,
        cost_rates: CostRates | None = None,
    ) -> None:
        self._transport = transport
        self._settings = settings or get_settings()
        self._attempt_ledger = attempt_ledger
        self._capability_store = capability_store
        self._capability_evidence_version = capability_evidence_version
        self._budget_ledger = budget_ledger
        self._cost_rates = cost_rates

    def close(self) -> None:
        self._transport.close()

    def complete(self, request: ModelRequest) -> ModelResponse:
        started_at = time.perf_counter()
        model = self._model_for_request(request)
        provider_request = self._provider_request(request, model=model)
        budget = self._reserve_budget(request)
        try:
            provider_response = self._transport.complete(provider_request)
        except ProviderTransportError as exc:
            self._record_attempt(
                request,
                self._reserve_on_attempt(exc.attempt, budget),
                latency_seconds=time.perf_counter() - started_at,
            )
            raise _map_transport_error(exc, role=request.role) from None

        attempt = self._reconcile_budget(request, provider_response.attempt, budget)
        structured = _parse_structured(provider_response.content)
        if structured is None:
            attempt = replace(attempt, terminal_status="response_parse_error")
            self._record_attempt(
                request,
                attempt,
                latency_seconds=time.perf_counter() - started_at,
            )
            logger.warning(
                "transport_gateway_parse_failed role=%s model=%s attempt_id=%s "
                "dispatch_state=%s provider_request_id=%s content_length=%s",
                request.role,
                model,
                attempt.attempt_id,
                attempt.dispatch_state,
                attempt.provider_request_id or "-",
                len(provider_response.content),
            )
            raise AppError(
                code="MODEL_OUTPUT_INVALID",
                message="Upstream model returned unparseable structured output",
                status_code=502,
                details=_attempt_details(attempt, role=request.role),
            )

        response = ModelResponse(
            structured=structured,
            prompt_ref=request.prompt_ref,
            usage=provider_response.attempt.usage,
            raw_model_ref=(
                f"{provider_response.attempt.transport}://{model}:"
                f"{provider_response.attempt.provider_request_id or 'na'}"
            ),
        )
        try:
            validated = validate_response_if_requested(
                request,
                response,
                finish_reason=provider_response.finish_reason,
                enforcement=self._settings.model_output_enforcement,
            )
        except AppError:
            self._record_attempt(
                request,
                replace(attempt, terminal_status="contract_validation_error"),
                latency_seconds=time.perf_counter() - started_at,
            )
            raise
        self._record_attempt(
            request,
            attempt,
            latency_seconds=time.perf_counter() - started_at,
        )
        return validated

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        """Normalize provider events and validate the terminal structured response."""

        from app.application.visible_stream import VisibleGrowth

        started_at = time.perf_counter()
        model = self._model_for_request(request)
        provider_request = self._provider_request(request, model=model)
        budget = self._reserve_budget(request)
        growth = VisibleGrowth(request.role)
        parts: list[str] = []
        terminal_attempt: AttemptMeta | None = None
        finish_reason: str | None = None
        usage: TokenUsage | None = None
        provider_request_id: str | None = None
        saw_done = False
        terminal_yielded = False
        events: Iterator[Any] | None = None
        try:
            events = self._transport.stream(provider_request)
            for event in events:
                if event.kind == "delta":
                    if event.text:
                        parts.append(event.text)
                        yield from growth.feed("".join(parts))
                    provider_request_id = event.provider_request_id or provider_request_id
                    usage = event.usage or usage
                    terminal_attempt = event.attempt or terminal_attempt
                elif event.kind == "done":
                    saw_done = True
                    finish_reason = event.finish_reason
                    provider_request_id = event.provider_request_id or provider_request_id
                    usage = event.usage or usage
                    terminal_attempt = event.attempt or terminal_attempt
                    break
                elif event.kind == "cancelled":
                    cancelled_attempt = event.attempt or terminal_attempt or AttemptMeta(
                        attempt_id=provider_request.attempt_id,
                        transport=type(self._transport).__name__,
                        model=model,
                        dispatch_state=DispatchState.UNKNOWN,
                        provider_request_id=provider_request_id,
                        usage=usage,
                        terminal_status="cancelled",
                    )
                    self._record_stream_attempt(
                        request,
                        replace(cancelled_attempt, terminal_status="cancelled"),
                        budget,
                        latency_seconds=time.perf_counter() - started_at,
                    )
                    raise AppError(
                        code="MODEL_STREAM_CANCELLED",
                        message="Model provider stream was cancelled",
                        status_code=499,
                        details={"role": request.role},
                    )
                elif event.kind == "error":
                    error_attempt = event.attempt or terminal_attempt or AttemptMeta(
                        attempt_id=provider_request.attempt_id,
                        transport=type(self._transport).__name__,
                        model=model,
                        dispatch_state=DispatchState.UNKNOWN,
                        provider_request_id=provider_request_id,
                        usage=usage,
                        terminal_status="error",
                    )
                    self._record_stream_attempt(
                        request,
                        replace(error_attempt, terminal_status="error"),
                        budget,
                        latency_seconds=time.perf_counter() - started_at,
                    )
                    raise AppError(
                        code="UPSTREAM_MODEL_ERROR",
                        message="Upstream model stream failed",
                        status_code=502,
                        details={"role": request.role},
                    )
        except GeneratorExit:
            if not terminal_yielded:
                cancelled_attempt = terminal_attempt or AttemptMeta(
                    attempt_id=provider_request.attempt_id,
                    transport=type(self._transport).__name__,
                    model=model,
                    dispatch_state=(
                        DispatchState.RESPONSE_STARTED
                        if parts
                        else DispatchState.UNKNOWN
                    ),
                    provider_request_id=provider_request_id,
                    usage=usage,
                    terminal_status="cancelled",
                )
                self._record_stream_attempt(
                    request,
                    replace(cancelled_attempt, terminal_status="cancelled"),
                    budget,
                    latency_seconds=time.perf_counter() - started_at,
                )
            raise
        except ProviderTransportError as exc:
            self._record_attempt(
                request,
                self._reserve_on_attempt(exc.attempt, budget),
                latency_seconds=time.perf_counter() - started_at,
            )
            raise _map_transport_error(exc, role=request.role) from None
        finally:
            if events is not None:
                close = getattr(events, "close", None)
                if callable(close):
                    close()

        if not saw_done:
            missing_done_attempt = terminal_attempt or AttemptMeta(
                attempt_id=provider_request.attempt_id,
                transport=type(self._transport).__name__,
                model=model,
                dispatch_state=DispatchState.UNKNOWN,
                provider_request_id=provider_request_id,
                usage=usage,
                terminal_status="missing_done",
            )
            self._record_stream_attempt(
                request,
                missing_done_attempt,
                budget,
                latency_seconds=time.perf_counter() - started_at,
            )
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="Upstream model stream ended without a result",
                status_code=502,
                details={"role": request.role},
            )
        structured = _parse_structured("".join(parts))
        if structured is None:
            parse_attempt = replace(
                terminal_attempt
                or AttemptMeta(
                    attempt_id=provider_request.attempt_id,
                    transport=type(self._transport).__name__,
                    model=model,
                    dispatch_state=DispatchState.RESPONSE_STARTED,
                    provider_request_id=provider_request_id,
                    usage=usage,
                    terminal_status="response_parse_error",
                ),
                terminal_status="response_parse_error",
            )
            self._record_stream_attempt(
                request,
                parse_attempt,
                budget,
                latency_seconds=time.perf_counter() - started_at,
            )
            raise AppError(
                code="MODEL_OUTPUT_INVALID",
                message="Upstream model returned unparseable structured output",
                status_code=502,
                details={"role": request.role, "content_empty": not bool(parts)},
            )
        attempt = terminal_attempt or AttemptMeta(
            attempt_id=provider_request.attempt_id,
            transport=type(self._transport).__name__,
            model=model,
            dispatch_state=DispatchState.COMPLETED,
            provider_request_id=provider_request_id,
            usage=usage,
            terminal_status="completed",
        )
        attempt = self._record_stream_attempt(
            request,
            attempt,
            budget,
            latency_seconds=time.perf_counter() - started_at,
        )
        response = ModelResponse(
            structured=structured,
            prompt_ref=request.prompt_ref,
            usage=attempt.usage,
            raw_model_ref=f"{attempt.transport}://{model}:{attempt.provider_request_id or 'na'}",
        )
        validated = validate_response_if_requested(
            request,
            response,
            finish_reason=finish_reason,
            enforcement=self._settings.model_output_enforcement,
        )
        terminal_yielded = True
        yield validated

    def _model_for_request(self, request: ModelRequest) -> str:
        settings = self._settings
        if settings.effective_model_gateway_mode != "live":
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="TransportModelGateway requires MODEL_GATEWAY_MODE=live",
                status_code=502,
                details={"gateway_mode": settings.effective_model_gateway_mode},
            )
        model = settings.model_name_for_role(request.role)
        missing: list[str] = []
        transport_name = str(
            getattr(self._transport, "transport_name", type(self._transport).__name__)
        ).strip().lower()
        if transport_name != "litellm" and not (settings.model_base_url or "").strip():
            missing.append("MODEL_BASE_URL")
        api_key = (settings.model_api_key or "").strip()
        if not api_key or is_placeholder_secret(api_key):
            missing.append("MODEL_API_KEY")
        if not model:
            missing.append("MODEL_NAME")
        if missing:
            raise AppError(
                code="MODEL_CONFIG_MISSING",
                message="AI model gateway is not configured for live transport",
                status_code=503,
                details={"missing_fields": missing, "gateway_mode": "live", "role": request.role},
            )
        return model

    def _provider_request(self, request: ModelRequest, *, model: str) -> ProviderRequest:
        settings = self._settings
        response_format = compile_response_format_if_requested(
            request,
            self._provider_capabilities(model),
            enforcement=self._settings.model_output_enforcement,
        )
        timeout_ms = (
            request.timeout_ms
            if request.timeout_ms is not None
            else settings.model_timeout_ms_for_role(request.role)
        )
        max_tokens = (
            request.max_output_tokens
            if request.max_output_tokens is not None
            else settings.model_max_output_tokens
        )
        return ProviderRequest(
            model=model,
            messages=_build_messages(request),
            provider=settings.model_provider,
            role=request.role,
            response_format=response_format,
            timeout_ms=timeout_ms,
            max_output_tokens=max_tokens,
            api_key=settings.model_api_key,
            api_base=settings.model_base_url,
            fallback_model_policy_ref=request.fallback_model_policy_ref,
            request_id=request.request_id,
        )

    def _provider_capabilities(self, model: str) -> ProviderCapabilities:
        settings = self._settings
        if self._capability_store is None:
            return ProviderCapabilities(
                provider=settings.model_provider,
                model=model,
                strict_json_schema=settings.model_strict_json_schema,
                json_object=settings.model_json_object,
                tool_call=settings.model_tool_call,
                content_parts=settings.model_content_parts,
                streaming_structured=settings.model_streaming_structured,
                max_schema_bytes=settings.model_max_schema_bytes,
            )
        transport_name = str(
            getattr(self._transport, "transport_name", type(self._transport).__name__)
        )
        litellm_version = str(getattr(self._transport, "litellm_version", "unknown"))
        key = (
            settings.model_provider,
            model,
            endpoint_fingerprint(settings.model_base_url or ""),
            transport_name,
            litellm_version,
        )
        snapshot = self._capability_store.get(key)
        if snapshot is None:
            raise AppError(
                code="MODEL_CAPABILITY_UNAVAILABLE",
                message="Provider capability evidence is unavailable",
                status_code=503,
                details={"provider": settings.model_provider, "model": model},
            )
        try:
            return snapshot.provider_capabilities(
                now=datetime.now(UTC),
                expected_evidence_version=self._capability_evidence_version,
            )
        except CapabilitySnapshotUnavailable:
            raise AppError(
                code="MODEL_CAPABILITY_UNAVAILABLE",
                message="Provider capability evidence is expired or invalid",
                status_code=503,
                details={"provider": settings.model_provider, "model": model},
            ) from None

    def _record_attempt(
        self,
        request: ModelRequest,
        attempt: AttemptMeta,
        *,
        latency_seconds: float | None = None,
    ) -> None:
        observe_model_attempt(
            role=request.role,
            attempt=attempt,
            latency_seconds=latency_seconds,
        )
        if self._attempt_ledger is None:
            return
        self._attempt_ledger.record(
            AttemptRecord.now(
                request_id=request.request_id,
                role=request.role,
                attempt=attempt,
            )
        )

    def _record_stream_attempt(
        self,
        request: ModelRequest,
        attempt: AttemptMeta,
        budget: BudgetRecord | None,
        *,
        latency_seconds: float | None = None,
    ) -> AttemptMeta:
        reconciled = self._reconcile_budget(request, attempt, budget)
        self._record_attempt(
            request,
            reconciled,
            latency_seconds=latency_seconds,
        )
        return reconciled

    def _reserve_budget(self, request: ModelRequest) -> BudgetRecord | None:
        if request.max_cost_usd_per_request is None:
            return None
        if self._budget_ledger is None or self._cost_rates is None:
            raise AppError(
                code="MODEL_BUDGET_CONFIG_MISSING",
                message="Model budget requires cost rates and a budget ledger",
                status_code=503,
                details={"role": request.role},
            )
        return self._budget_ledger.reserve(
            request.request_id,
            Decimal(str(request.max_cost_usd_per_request)),
        )

    def _reconcile_budget(
        self,
        request: ModelRequest,
        attempt: AttemptMeta,
        budget: BudgetRecord | None,
    ) -> AttemptMeta:
        if budget is None or self._budget_ledger is None or self._cost_rates is None:
            return attempt
        usage = attempt.usage
        if usage is None:
            return replace(attempt, cost_reserved=budget.reserved_usd)
        actual = self._cost_rates.cost(usage)
        current = self._budget_ledger.get(request.request_id)
        previous = (
            current.actual_usd
            if current is not None and current.actual_usd is not None
            else Decimal("0")
        )
        accumulated = previous + actual
        try:
            self._budget_ledger.settle(request.request_id, accumulated)
        except ModelBudgetExceeded:
            enriched = replace(
                attempt,
                cost_reserved=budget.reserved_usd,
                cost_actual=accumulated,
            )
            self._record_attempt(request, enriched)
            raise AppError(
                code="MODEL_BUDGET_EXCEEDED",
                message="Model request exceeded its configured cost budget",
                status_code=429,
                details={"role": request.role, "attempt_id": attempt.attempt_id},
            ) from None
        return replace(
            attempt,
            cost_reserved=budget.reserved_usd,
            cost_actual=accumulated,
        )

    @staticmethod
    def _reserve_on_attempt(
        attempt: AttemptMeta,
        budget: BudgetRecord | None,
    ) -> AttemptMeta:
        if budget is None:
            return attempt
        return replace(attempt, cost_reserved=budget.reserved_usd)


def _map_transport_error(exc: ProviderTransportError, *, role: str) -> AppError:
    if exc.code == "UPSTREAM_TIMEOUT":
        code = "UPSTREAM_TIMEOUT"
        status_code = 504
        message = "Upstream model request timed out"
    elif exc.code == "PROVIDER_STREAMING_UNSUPPORTED":
        code = "MODEL_STREAMING_UNSUPPORTED"
        status_code = 502
        message = "Provider transport does not support streaming"
    else:
        code = exc.code
        status_code = 502
        message = "Upstream model transport failed"
    return AppError(
        code=code,
        message=message,
        status_code=status_code,
        details=_attempt_details(exc.attempt, role=role),
    )


def _attempt_details(attempt: AttemptMeta, *, role: str) -> dict[str, Any]:
    return {
        "role": role,
        "attempt_id": attempt.attempt_id,
        "transport": attempt.transport,
        "model": attempt.model,
        "dispatch_state": attempt.dispatch_state,
        "provider_request_id": attempt.provider_request_id,
        "terminal_status": attempt.terminal_status,
    }


def _parse_structured(content: str) -> dict[str, Any] | None:
    text = content.strip()
    if not text:
        return None
    if text.startswith("```"):
        lines = text.split("\n")
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return data if isinstance(data, dict) else None


def _build_messages(request: ModelRequest) -> list[dict[str, str]]:
    system = system_prompt_for(request.role)
    repair_instruction = request.context.get("_repair_instruction")
    if isinstance(repair_instruction, str) and repair_instruction.strip():
        system += (
            "\n"
            + repair_instruction.strip()
            + " Return only the corrected JSON object; do not explain the fix."
        )
    context_blob = {
        "prompt_ref": request.prompt_ref.to_dict(),
        "model_policy_ref": request.model_policy_ref,
        "partitions": _sanitize_context_partitions(request.context),
    }
    return [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": json.dumps(context_blob, ensure_ascii=False, separators=(",", ":")),
        },
    ]


def _sanitize_context_partitions(context: dict[str, Any]) -> dict[str, Any]:
    allowed_keys = (
        "trusted_curriculum",
        "untrusted_user",
        "learner_summary",
        "graph_state",
        "committed_decision",
        "recent_turns_truncated",
    )
    out: dict[str, Any] = {}
    for key in allowed_keys:
        if key in context:
            out[key] = context[key]
    for key, value in context.items():
        if key in out or key.startswith("secret") or key.endswith("_api_key"):
            continue
        out[key] = value
    serialized = json.dumps(out, ensure_ascii=False, default=str)
    if len(serialized) > 48_000:
        out = {
            key: out[key]
            for key in ("trusted_curriculum", "untrusted_user", "committed_decision")
            if key in out
        }
    return out
