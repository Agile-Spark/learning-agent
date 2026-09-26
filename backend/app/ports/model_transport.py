"""Provider transport port and attempt metadata contract."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal, Protocol
from uuid import uuid4

from app.ports.model_gateway import TokenUsage


class DispatchState(StrEnum):
    """What the transport can prove about provider request dispatch."""

    NOT_SENT = "not_sent"
    DISPATCHING = "dispatching"
    SENT = "sent"
    RESPONSE_STARTED = "response_started"
    COMPLETED = "completed"
    UNKNOWN = "unknown"


def new_attempt_id() -> str:
    """Create an opaque identifier for one provider attempt."""

    return uuid4().hex


@dataclass(frozen=True, slots=True)
class AttemptMeta:
    """Metadata emitted for every successful or failed provider attempt."""

    attempt_id: str
    transport: str
    model: str
    dispatch_state: DispatchState
    provider_request_id: str | None = None
    usage: TokenUsage | None = None
    cost_reserved: Decimal | None = None
    cost_actual: Decimal | None = None
    terminal_status: str = "unknown"


@dataclass(frozen=True, slots=True)
class ProviderRequest:
    """Provider-neutral request assembled by the Gateway."""

    model: str
    messages: list[dict[str, Any]]
    provider: str | None = None
    role: str | None = None
    response_format: dict[str, Any] | None = None
    timeout_ms: int | None = None
    max_output_tokens: int | None = None
    api_key: str | None = None
    api_base: str | None = None
    fallback_model_policy_ref: str | None = None
    attempt_id: str = field(default_factory=new_attempt_id)
    request_id: str = field(default_factory=new_attempt_id)


@dataclass(frozen=True, slots=True)
class ProviderResponse:
    """Normalized synchronous provider response."""

    content: str
    attempt: AttemptMeta
    finish_reason: str | None = None


ProviderEventKind = Literal["delta", "done", "error", "cancelled"]


@dataclass(frozen=True, slots=True)
class ProviderEvent:
    """Normalized event emitted by a synchronous provider stream."""

    kind: ProviderEventKind
    text: str | None = None
    finish_reason: str | None = None
    provider_request_id: str | None = None
    usage: TokenUsage | None = None
    attempt: AttemptMeta | None = None


class ProviderTransportError(Exception):
    """Safe transport failure carrying the authoritative attempt metadata."""

    def __init__(self, message: str, *, attempt: AttemptMeta, code: str) -> None:
        self.code = code
        self.attempt = attempt
        super().__init__(message)


class ModelTransport(Protocol):
    """Synchronous provider transport used by the contract-aware Gateway."""

    def complete(self, request: ProviderRequest) -> ProviderResponse: ...

    def stream(self, request: ProviderRequest) -> Iterator[ProviderEvent]: ...

    def close(self) -> None: ...
