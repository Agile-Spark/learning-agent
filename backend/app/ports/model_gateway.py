"""Model gateway port (Fake / Recorded / OpenAI-compatible live)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable
from uuid import uuid4

from app.contracts.model_outputs import ContractRef, ValidatedOutput

StreamingMode = Literal["disabled", "provider_stream", "validated_projection"]


@dataclass(frozen=True, slots=True)
class PromptRef:
    id: str
    version: str

    def to_dict(self) -> dict[str, str]:
        return {"id": self.id, "version": self.version}


@dataclass(frozen=True, slots=True)
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass
class ModelRequest:
    """Shape aligned with architecture 01 §5.1 (fields present even when null)."""

    role: str
    prompt_ref: PromptRef
    context: dict[str, Any] = field(default_factory=dict)
    model_policy_ref: str = "teaching_decision_v0_fake"
    timeout_ms: int | None = None
    max_output_tokens: int | None = None
    max_retries: int | None = None
    fallback_model_policy_ref: str | None = None
    max_cost_usd_per_request: float | None = None
    output_contract_ref: ContractRef | None = None
    streaming_mode: StreamingMode = "disabled"
    request_id: str = field(default_factory=lambda: uuid4().hex)


@dataclass
class ModelResponse:
    structured: dict[str, Any]
    prompt_ref: PromptRef
    usage: TokenUsage | None = None
    raw_model_ref: str | None = None
    output_contract_ref: ContractRef | None = None
    validated_output: ValidatedOutput[Any] | None = None


class ModelGateway(Protocol):
    def complete(self, request: ModelRequest) -> ModelResponse: ...


@runtime_checkable
class StreamingModelGateway(ModelGateway, Protocol):
    def stream(self, request: ModelRequest) -> Iterator[Any]: ...
