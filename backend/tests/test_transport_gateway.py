from __future__ import annotations

import json
from collections.abc import Generator, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest

from app.adapters.llm.litellm_transport import LiteLLMTransport
from app.adapters.llm.transport_gateway import TransportModelGateway
from app.application.model_budget import CostRates, InMemoryRequestBudgetLedger
from app.application.visible_stream import StreamDelta
from app.contracts.model_outputs import (
    ContractRef,
    DiagnosticFollowupV1,
    ProviderCapabilities,
)
from app.core.config import Settings
from app.core.errors import AppError
from app.ports.attempt_ledger import InMemoryAttemptLedger
from app.ports.model_capabilities import (
    CapabilitySnapshot,
    InMemoryCapabilitySnapshotStore,
    endpoint_fingerprint,
)
from app.ports.model_gateway import (
    ModelRequest,
    ModelResponse,
    PromptRef,
    StreamingMode,
    TokenUsage,
)
from app.ports.model_transport import (
    AttemptMeta,
    DispatchState,
    ProviderEvent,
    ProviderRequest,
    ProviderResponse,
)


def _settings(**changes: Any) -> Settings:
    values: dict[str, Any] = {
        "app_env": "local",
        "model_gateway_mode": "live",
        "model_api_key": "test-key",
        "model_base_url": "https://provider.invalid/v1",
        "model_name": "deepseek-chat",
        "model_output_enforcement": "strict",
        "model_json_object": True,
        "model_strict_json_schema": True,
        "model_max_retries": 0,
    }
    values.update(changes)
    return Settings(**values)


def _request(*, mode: StreamingMode = "disabled") -> ModelRequest:
    return ModelRequest(
        role="diagnostic_followup",
        prompt_ref=PromptRef(id="diagnostic_followup", version="0.1.0"),
        context={"untrusted": {"turns": []}},
        model_policy_ref="diagnostic_followup_v0_live",
        output_contract_ref=ContractRef(id="DiagnosticFollowup", version="1"),
        streaming_mode=mode,
    )


def _provider_payload(content: str) -> dict[str, Any]:
    return {
        "id": "provider-gateway-1",
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 7, "total_tokens": 12},
    }


def test_transport_gateway_uses_contract_runtime_and_transport_metadata() -> None:
    seen: dict[str, Any] = {}

    def completion(**kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return _provider_payload(
            json.dumps(
                {
                    "schema_version": "DiagnosticFollowupV1",
                    "question": "请举一个具体例子？",
                }
            )
        )

    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=completion),
        settings=_settings(),
    )
    response = gateway.complete(_request())

    assert response.validated_output is not None
    assert isinstance(response.validated_output.value, DiagnosticFollowupV1)
    assert response.validated_output.value.question == "请举一个具体例子？"
    assert response.usage == TokenUsage(5, 7, 12)
    assert response.raw_model_ref == "litellm://deepseek-chat:provider-gateway-1"
    assert seen["response_format"]["type"] == "json_schema"
    assert seen["response_format"]["json_schema"]["strict"] is True
    assert seen["num_retries"] == 0


def test_transport_gateway_uses_explicit_json_object_contract_variant() -> None:
    seen: dict[str, Any] = {}

    def completion(**kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return _provider_payload(
            json.dumps(
                {
                    "schema_version": "DiagnosticFollowupV1",
                    "question": "请举一个具体例子？",
                }
            )
        )

    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=completion),
        settings=_settings(
            model_output_enforcement="json_object",
            model_strict_json_schema=False,
        ),
    )

    response = gateway.complete(_request())

    assert response.validated_output is not None
    assert response.output_contract_ref is not None
    assert response.output_contract_ref.version == "1.json_object"
    assert seen["response_format"] == {"type": "json_object"}


def test_transport_gateway_records_attempt_in_ledger() -> None:
    ledger = InMemoryAttemptLedger()
    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=lambda **_: _provider_payload(
            json.dumps(
                {
                    "schema_version": "DiagnosticFollowupV1",
                    "question": "请举一个具体例子？",
                }
            )
        )),
        settings=_settings(),
        attempt_ledger=ledger,
    )
    request = _request()

    gateway.complete(request)

    records = ledger.list_for_request(request.request_id)
    assert len(records) == 1
    assert records[0].attempt.dispatch_state == DispatchState.COMPLETED
    assert records[0].attempt.provider_request_id == "provider-gateway-1"


def test_transport_gateway_records_sync_parse_failure_terminal_status() -> None:
    ledger = InMemoryAttemptLedger()
    gateway = TransportModelGateway(
        transport=LiteLLMTransport(
            completion=lambda **_: _provider_payload("not-json")
        ),
        settings=_settings(),
        attempt_ledger=ledger,
    )
    request = _request()

    with pytest.raises(AppError) as exc_info:
        gateway.complete(request)

    assert exc_info.value.code == "MODEL_OUTPUT_INVALID"
    records = ledger.list_for_request(request.request_id)
    assert len(records) == 1
    assert records[0].attempt.terminal_status == "response_parse_error"


def test_transport_gateway_requires_current_capability_snapshot() -> None:
    settings = _settings()
    now = datetime.now(UTC)
    snapshot = CapabilitySnapshot(
        provider=settings.model_provider,
        model=settings.model_name or "",
        endpoint_fingerprint=endpoint_fingerprint(settings.model_base_url or ""),
        transport="litellm",
        litellm_version=LiteLLMTransport.litellm_version,
        capabilities=ProviderCapabilities(
            provider=settings.model_provider,
            model=settings.model_name or "",
            strict_json_schema=True,
            json_object=True,
        ),
        probed_at=now,
        evidence_version="probe-v1",
        expires_at=now + timedelta(minutes=5),
    )
    store = InMemoryCapabilitySnapshotStore({snapshot.key: snapshot})
    gateway = TransportModelGateway(
        transport=LiteLLMTransport(
            completion=lambda **_: _provider_payload(
                json.dumps(
                    {
                        "schema_version": "DiagnosticFollowupV1",
                        "question": "请举一个具体例子？",
                    }
                )
            )
        ),
        settings=settings,
        capability_store=store,
    )

    response = gateway.complete(_request())

    assert response.validated_output is not None


def test_transport_gateway_fails_closed_for_missing_capability_snapshot() -> None:
    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=lambda **_: _provider_payload("{}")),
        settings=_settings(),
        capability_store=InMemoryCapabilitySnapshotStore(),
    )

    with pytest.raises(AppError) as exc_info:
        gateway.complete(_request())

    assert exc_info.value.code == "MODEL_CAPABILITY_UNAVAILABLE"


def test_transport_gateway_reconciles_budget_and_records_actual_cost() -> None:
    ledger = InMemoryRequestBudgetLedger()
    attempts = InMemoryAttemptLedger()
    gateway = TransportModelGateway(
        transport=LiteLLMTransport(
            completion=lambda **_: _provider_payload(
                json.dumps(
                    {
                        "schema_version": "DiagnosticFollowupV1",
                        "question": "请举一个具体例子？",
                    }
                )
            )
        ),
        settings=_settings(),
        attempt_ledger=attempts,
        budget_ledger=ledger,
        cost_rates=CostRates(Decimal("0.1"), Decimal("0.1")),
    )
    request = _request()
    request.max_cost_usd_per_request = 0.001

    with pytest.raises(AppError) as exc_info:
        gateway.complete(request)

    assert exc_info.value.code == "MODEL_BUDGET_EXCEEDED"
    recorded = attempts.list_for_request(request.request_id)
    assert len(recorded) == 1
    assert recorded[0].attempt.cost_actual == Decimal("0.001200")


def test_transport_gateway_accumulates_cost_across_attempts_for_request() -> None:
    content = json.dumps(
        {
            "schema_version": "DiagnosticFollowupV1",
            "question": "请举一个具体例子？",
        }
    )
    responses = iter([_provider_payload(content), _provider_payload(content)])
    attempts = InMemoryAttemptLedger()
    budget = InMemoryRequestBudgetLedger()
    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=lambda **_: next(responses)),
        settings=_settings(),
        attempt_ledger=attempts,
        budget_ledger=budget,
        cost_rates=CostRates(Decimal("0.1"), Decimal("0.1")),
    )
    request = _request()
    request.max_cost_usd_per_request = 0.002

    gateway.complete(request)
    with pytest.raises(AppError) as exc_info:
        gateway.complete(request)

    assert exc_info.value.code == "MODEL_BUDGET_EXCEEDED"
    settled = budget.get(request.request_id)
    assert settled is not None
    assert settled.actual_usd == Decimal("0.001200")
    recorded = attempts.list_for_request(request.request_id)
    assert len(recorded) == 2
    assert recorded[0].attempt.cost_actual == Decimal("0.001200")
    assert recorded[1].attempt.cost_actual == Decimal("0.002400")


def test_transport_gateway_maps_error_with_attempt_metadata() -> None:
    class TimeoutErrorFromProvider(Exception):
        pass

    def completion(**_: Any) -> None:
        raise TimeoutErrorFromProvider()

    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=completion),
        settings=_settings(),
    )

    with pytest.raises(AppError) as exc_info:
        gateway.complete(_request())

    assert exc_info.value.code == "UPSTREAM_TIMEOUT"
    assert exc_info.value.status_code == 504
    assert exc_info.value.details["transport"] == "litellm"
    assert exc_info.value.details["dispatch_state"] == DispatchState.UNKNOWN
    assert "provider" not in str(exc_info.value).lower()


def test_transport_gateway_records_reserved_budget_on_unknown_failure() -> None:
    class ProviderTimeout(Exception):
        pass

    attempts = InMemoryAttemptLedger()
    budget = InMemoryRequestBudgetLedger()

    def completion(**_: Any) -> None:
        raise ProviderTimeout()

    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=completion),
        settings=_settings(),
        attempt_ledger=attempts,
        budget_ledger=budget,
        cost_rates=CostRates(Decimal("0.1"), Decimal("0.1")),
    )
    request = _request()
    request.max_cost_usd_per_request = 0.01

    with pytest.raises(AppError) as exc_info:
        gateway.complete(request)

    assert exc_info.value.code == "UPSTREAM_TIMEOUT"
    recorded = attempts.list_for_request(request.request_id)
    assert len(recorded) == 1
    assert recorded[0].attempt.cost_reserved == Decimal("0.01")
    assert recorded[0].attempt.cost_actual is None


def test_transport_gateway_emits_model_attempt_metrics() -> None:
    from app.core.metrics import render_metrics

    gateway = TransportModelGateway(
        transport=LiteLLMTransport(
            completion=lambda **_: _provider_payload(
                json.dumps(
                    {
                        "schema_version": "DiagnosticFollowupV1",
                        "question": "请举一个具体例子？",
                    }
                )
            )
        ),
        settings=_settings(),
    )

    gateway.complete(_request())

    metrics = render_metrics().decode("utf-8")
    assert "llm_attempts_total" in metrics
    assert "llm_tokens_total" in metrics
    assert "llm_request_duration_seconds" in metrics


def test_transport_gateway_emits_model_error_metric() -> None:
    from app.core.metrics import render_metrics

    gateway = TransportModelGateway(
        transport=LiteLLMTransport(
            completion=lambda **_: _provider_payload("not-json")
        ),
        settings=_settings(),
    )

    with pytest.raises(AppError) as exc_info:
        gateway.complete(_request())

    assert exc_info.value.code == "MODEL_OUTPUT_INVALID"
    assert "llm_errors_total" in render_metrics().decode("utf-8")


def test_transport_gateway_fails_closed_for_missing_live_config() -> None:
    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=lambda **_: _provider_payload("{}")),
        settings=_settings(model_api_key=""),
    )

    with pytest.raises(AppError) as exc_info:
        gateway.complete(_request())

    assert exc_info.value.code == "MODEL_CONFIG_MISSING"
    assert "MODEL_API_KEY" in exc_info.value.details["missing_fields"]


def test_litellm_native_provider_can_use_default_endpoint() -> None:
    seen: dict[str, Any] = {}

    def completion(**kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return _provider_payload(
            json.dumps(
                {
                    "schema_version": "DiagnosticFollowupV1",
                    "question": "请举一个具体例子？",
                }
            )
        )

    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=completion),
        settings=_settings(model_provider="anthropic", model_base_url=None),
    )

    response = gateway.complete(_request())

    assert response.validated_output is not None
    assert "base_url" not in seen
    assert seen["custom_llm_provider"] == "anthropic"


class _EventTransport:
    def __init__(self) -> None:
        self.closed = False

    def complete(self, _: ProviderRequest) -> ProviderResponse:
        raise AssertionError("stream test must not call complete")

    def stream(self, request: ProviderRequest) -> Iterator[ProviderEvent]:
        attempt = AttemptMeta(
            attempt_id=request.attempt_id,
            transport="event-test",
            model=request.model,
            dispatch_state=DispatchState.RESPONSE_STARTED,
            provider_request_id="provider-stream-1",
            usage=TokenUsage(2, 3, 5),
            terminal_status="completed",
        )
        yield ProviderEvent(
            kind="delta",
            text='{"schema_version":"DiagnosticFollowupV1","question":"请举',
            attempt=attempt,
        )
        yield ProviderEvent(
            kind="delta",
            text='一个具体例子？"}',
            attempt=attempt,
        )
        yield ProviderEvent(
            kind="done",
            finish_reason="stop",
            provider_request_id="provider-stream-1",
            usage=TokenUsage(2, 3, 5),
            attempt=attempt,
        )

    def close(self) -> None:
        self.closed = True


class _InvalidStreamTransport(_EventTransport):
    def stream(self, request: ProviderRequest) -> Iterator[ProviderEvent]:
        attempt = AttemptMeta(
            attempt_id=request.attempt_id,
            transport="event-test",
            model=request.model,
            dispatch_state=DispatchState.RESPONSE_STARTED,
            provider_request_id="provider-stream-invalid",
            terminal_status="completed",
        )
        yield ProviderEvent(kind="delta", text="not-json", attempt=attempt)
        yield ProviderEvent(kind="done", attempt=attempt)


class _CancelledStreamTransport(_EventTransport):
    def stream(self, request: ProviderRequest) -> Iterator[ProviderEvent]:
        yield ProviderEvent(
            kind="cancelled",
            attempt=AttemptMeta(
                attempt_id=request.attempt_id,
                transport="event-test",
                model=request.model,
                dispatch_state=DispatchState.RESPONSE_STARTED,
                terminal_status="cancelled",
            ),
        )


class _ClosablePartialStreamTransport(_EventTransport):
    def __init__(self) -> None:
        super().__init__()
        self.stream_closed = False

    def stream(self, request: ProviderRequest) -> Iterator[ProviderEvent]:
        try:
            yield ProviderEvent(
                kind="delta",
                text='{"schema_version":"DiagnosticFollowupV1","question":"partial',
                attempt=AttemptMeta(
                    attempt_id=request.attempt_id,
                    transport="event-test",
                    model=request.model,
                    dispatch_state=DispatchState.RESPONSE_STARTED,
                    terminal_status="streaming",
                ),
            )
            yield ProviderEvent(kind="done")
        finally:
            self.stream_closed = True


def test_transport_gateway_records_stream_parse_failure() -> None:
    attempts = InMemoryAttemptLedger()
    request = _request(mode="provider_stream")
    gateway = TransportModelGateway(
        transport=_InvalidStreamTransport(),
        settings=_settings(),
        attempt_ledger=attempts,
    )

    with pytest.raises(AppError) as exc_info:
        list(gateway.stream(request))

    assert exc_info.value.code == "MODEL_OUTPUT_INVALID"
    recorded = attempts.list_for_request(request.request_id)
    assert len(recorded) == 1
    assert recorded[0].attempt.terminal_status == "response_parse_error"


def test_transport_gateway_records_stream_cancellation() -> None:
    attempts = InMemoryAttemptLedger()
    request = _request(mode="provider_stream")
    gateway = TransportModelGateway(
        transport=_CancelledStreamTransport(),
        settings=_settings(),
        attempt_ledger=attempts,
    )

    with pytest.raises(AppError) as exc_info:
        list(gateway.stream(request))

    assert exc_info.value.code == "MODEL_STREAM_CANCELLED"
    recorded = attempts.list_for_request(request.request_id)
    assert len(recorded) == 1
    assert recorded[0].attempt.terminal_status == "cancelled"


def test_transport_gateway_closes_provider_stream_on_client_disconnect() -> None:
    transport = _ClosablePartialStreamTransport()
    attempts = InMemoryAttemptLedger()
    gateway = TransportModelGateway(
        transport=transport,
        settings=_settings(),
        attempt_ledger=attempts,
    )

    request = _request(mode="provider_stream")
    stream = cast(Generator[Any, None, None], gateway.stream(request))
    first = next(stream)
    assert isinstance(first, StreamDelta)
    stream.close()

    assert transport.stream_closed is True
    recorded = attempts.list_for_request(request.request_id)
    assert len(recorded) == 1
    assert recorded[0].attempt.terminal_status == "cancelled"
    assert recorded[0].attempt.dispatch_state == DispatchState.RESPONSE_STARTED


def test_transport_gateway_normalizes_provider_events_and_closes_transport() -> None:
    transport = _EventTransport()
    gateway = TransportModelGateway(transport=transport, settings=_settings())
    items = list(gateway.stream(_request(mode="provider_stream")))

    terminal = items[-1]
    assert isinstance(terminal, ModelResponse)
    assert terminal.validated_output is not None
    assert terminal.validated_output.value.question == "请举一个具体例子？"
    assert terminal.raw_model_ref == "event-test://deepseek-chat:provider-stream-1"
    gateway.close()
    assert transport.closed is True


def test_litellm_transport_streaming_is_not_silently_faked() -> None:
    gateway = TransportModelGateway(
        transport=LiteLLMTransport(completion=lambda **_: _provider_payload("{}")),
        settings=_settings(),
    )

    with pytest.raises(AppError) as exc_info:
        list(gateway.stream(_request(mode="provider_stream")))

    assert exc_info.value.code == "MODEL_STREAMING_UNSUPPORTED"
