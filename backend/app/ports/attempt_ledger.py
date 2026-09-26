"""Attempt Ledger port for provider-call audit and fallback decisions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.ports.model_transport import AttemptMeta


@dataclass(frozen=True, slots=True)
class AttemptRecord:
    """One immutable observation of a provider attempt."""

    request_id: str
    role: str
    attempt: AttemptMeta
    recorded_at: datetime

    @classmethod
    def now(
        cls,
        *,
        request_id: str,
        role: str,
        attempt: AttemptMeta,
    ) -> AttemptRecord:
        return cls(
            request_id=request_id,
            role=role,
            attempt=attempt,
            recorded_at=datetime.now(UTC),
        )


class AttemptLedger(Protocol):
    """Storage boundary; persistence is supplied by a later deployment adapter."""

    def record(self, record: AttemptRecord) -> None: ...

    def get(self, attempt_id: str) -> AttemptRecord | None: ...

    def list_for_request(self, request_id: str) -> Sequence[AttemptRecord]: ...


class InMemoryAttemptLedger:
    """Deterministic ledger for tests and local pre-gray validation."""

    def __init__(self) -> None:
        self._records: dict[str, AttemptRecord] = {}

    def record(self, record: AttemptRecord) -> None:
        existing = self._records.get(record.attempt.attempt_id)
        if existing is not None and (
            existing.request_id != record.request_id
            or existing.role != record.role
            or existing.attempt != record.attempt
        ):
            raise ValueError(f"attempt_id already recorded: {record.attempt.attempt_id}")
        if existing is not None:
            return
        self._records[record.attempt.attempt_id] = record

    def get(self, attempt_id: str) -> AttemptRecord | None:
        return self._records.get(attempt_id)

    def list_for_request(self, request_id: str) -> Sequence[AttemptRecord]:
        return tuple(
            record for record in self._records.values() if record.request_id == request_id
        )
