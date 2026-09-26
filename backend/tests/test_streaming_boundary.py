from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from typing import Any

import pytest

from app.api.stream_turn import iter_generation_sse
from app.application.generation_gate import (
    GenerationCancelled,
    cancel_event_var,
    delta_sink_var,
    emit_delta,
)
from app.application.visible_stream import StreamDelta, consume_model
from app.contracts.model_outputs import ContractRef
from app.core.errors import AppError
from app.ports.model_gateway import (
    ModelRequest,
    ModelResponse,
    PromptRef,
    StreamingMode,
    TokenUsage,
)


def _request(*, mode: StreamingMode) -> ModelRequest:
    return ModelRequest(
        role="profile_chat",
        prompt_ref=PromptRef(id="profile_chat", version="0.3.0"),
        context={},
        model_policy_ref="profile_chat_v0_fake",
        output_contract_ref=ContractRef(id="ProfileChatReply", version="1"),
        streaming_mode=mode,
    )


def _response() -> ModelResponse:
    return ModelResponse(
        structured={
            "assistant_message": "hello",
            "content_format": "text/plain",
            "suggested_profile_updates": None,
        },
        prompt_ref=PromptRef(id="profile_chat", version="0.3.0"),
        usage=TokenUsage(1, 2, 3),
    )


class _Gateway:
    def __init__(self) -> None:
        self.complete_calls = 0
        self.stream_calls = 0

    def complete(self, _: ModelRequest) -> ModelResponse:
        self.complete_calls += 1
        return _response()

    def stream(self, _: ModelRequest) -> Iterator[StreamDelta | ModelResponse]:
        self.stream_calls += 1
        yield StreamDelta(field="assistant_message", text="provider")
        yield _response()


class _CompleteOnlyGateway:
    def complete(self, _: ModelRequest) -> ModelResponse:
        return _response()


def test_disabled_mode_calls_complete_without_deltas() -> None:
    gateway = _Gateway()
    deltas: list[tuple[str, str]] = []

    from app.application.generation_gate import delta_sink_var

    token = delta_sink_var.set(lambda field, text: deltas.append((field, text)))
    try:
        response = consume_model(gateway, _request(mode="disabled"))
    finally:
        delta_sink_var.reset(token)

    assert response.structured["assistant_message"] == "hello"
    assert gateway.complete_calls == 1
    assert gateway.stream_calls == 0
    assert deltas == []


def test_validated_projection_completes_before_projecting_deltas() -> None:
    gateway = _Gateway()
    deltas: list[tuple[str, str]] = []

    from app.application.generation_gate import delta_sink_var

    token = delta_sink_var.set(lambda field, text: deltas.append((field, text)))
    try:
        consume_model(gateway, _request(mode="validated_projection"))
    finally:
        delta_sink_var.reset(token)

    assert gateway.complete_calls == 1
    assert gateway.stream_calls == 0
    assert deltas == [("assistant_message", "he"), ("assistant_message", "llo")]


def test_provider_stream_requires_an_explicit_streaming_capability() -> None:
    with pytest.raises(AppError) as exc_info:
        consume_model(_CompleteOnlyGateway(), _request(mode="provider_stream"))

    assert exc_info.value.code == "MODEL_STREAMING_UNSUPPORTED"


def test_provider_stream_uses_gateway_stream_only_when_selected() -> None:
    gateway = _Gateway()
    deltas: list[tuple[str, str]] = []

    from app.application.generation_gate import delta_sink_var

    token = delta_sink_var.set(lambda field, text: deltas.append((field, text)))
    try:
        response = consume_model(gateway, _request(mode="provider_stream"))
    finally:
        delta_sink_var.reset(token)

    assert response.structured["assistant_message"] == "hello"
    assert gateway.complete_calls == 0
    assert gateway.stream_calls == 1
    assert deltas == [("assistant_message", "provider")]


def test_consume_model_closes_gateway_stream_when_cancelled() -> None:
    closed = False

    class _CancellableGateway:
        def complete(self, _: ModelRequest) -> ModelResponse:
            raise AssertionError("cancellation test must stream")

        def stream(self, _: ModelRequest) -> Iterator[StreamDelta | ModelResponse]:
            nonlocal closed
            try:
                yield StreamDelta(field="assistant_message", text="partial")
                yield StreamDelta(field="assistant_message", text="unreachable")
            finally:
                closed = True

    cancel = threading.Event()
    sink_token = delta_sink_var.set(lambda *_: cancel.set())
    cancel_token = cancel_event_var.set(cancel)
    try:
        with pytest.raises(GenerationCancelled):
            consume_model(_CancellableGateway(), _request(mode="provider_stream"))
    finally:
        delta_sink_var.reset(sink_token)
        cancel_event_var.reset(cancel_token)

    assert closed is True


def _events(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    chunks = [chunk for chunk in body.split("\n\n") if chunk.strip()]
    for chunk in chunks:
        lines = chunk.splitlines()
        name = next(line[7:] for line in lines if line.startswith("event: "))
        payload = json.loads(next(line[6:] for line in lines if line.startswith("data: ")))
        events.append((name, payload))
    return events


def test_failed_stream_marks_partial_output_as_discarded() -> None:
    def work() -> None:
        emit_delta("assistant_message", "partial")
        raise AppError(
            code="MODEL_OUTPUT_INVALID",
            message="invalid model output",
            status_code=502,
        )

    events = _events("".join(iter_generation_sse(work, lambda payload: payload)))

    assert [name for name, _ in events] == ["delta", "error"]
    assert events[-1][1]["partial_output_discarded"] is True


def test_cancelled_stream_emits_cancelled_without_done() -> None:
    def work() -> None:
        raise GenerationCancelled()

    events = _events("".join(iter_generation_sse(work, lambda payload: payload)))

    assert [name for name, _ in events] == ["cancelled"]
    assert events[0][1]["partial_output_discarded"] is False
