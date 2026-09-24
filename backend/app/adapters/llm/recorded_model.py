"""Recorded model gateway — fixture replay, no silent real-model fallback."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from app.adapters.llm.contract_validation import validate_response_if_requested
from app.ports.model_gateway import ModelRequest, ModelResponse, PromptRef, TokenUsage


class RecordedModelGateway:
    """Replay ``(fixture_id, turn_index)`` responses; unknown keys fail hard."""

    def __init__(self, fixtures: dict[tuple[str, int], dict[str, Any]]) -> None:
        self._fixtures = dict(fixtures)
        self._counters: dict[str, int] = {}

    def complete(self, request: ModelRequest) -> ModelResponse:
        fixture_id = str(request.context.get("fixture_id") or request.model_policy_ref)
        turn_index = self._counters.get(fixture_id, 0)
        key = (fixture_id, turn_index)
        if key not in self._fixtures:
            raise KeyError(
                f"RecordedModelGateway missing fixture for {key!r}; "
                "silent fallback to live model is forbidden"
            )
        self._counters[fixture_id] = turn_index + 1
        payload = dict(self._fixtures[key])
        prompt = payload.get("prompt_ref") or {
            "id": request.prompt_ref.id,
            "version": request.prompt_ref.version,
        }
        response = ModelResponse(
            structured=dict(payload.get("structured") or payload),
            prompt_ref=PromptRef(
                id=str(prompt["id"]),
                version=str(prompt["version"]),
            ),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref=f"recorded://{fixture_id}:{turn_index}",
        )
        return validate_response_if_requested(request, response)

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        from app.application.visible_stream import project_stream

        response = self.complete(request)
        yield from project_stream(request.role, response)
