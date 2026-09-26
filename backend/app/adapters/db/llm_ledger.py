"""Durable adapters for LLM capability snapshots and Attempt Ledger."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.adapters.db.durable import list_durable, upsert_durable
from app.application.model_budget import (
    BudgetRecord,
    ModelBudgetExceeded,
    RequestBudgetLedger,
)
from app.ports.attempt_ledger import AttemptLedger, AttemptRecord
from app.ports.model_capabilities import (
    CapabilitySnapshot,
    CapabilitySnapshotStore,
)
from app.ports.model_gateway import TokenUsage
from app.ports.model_transport import AttemptMeta, DispatchState

_OWNER = "system"
_CAPABILITY_KIND = "llm_capability_snapshot"
_ATTEMPT_KIND = "llm_attempt"


class SqlAlchemyCapabilitySnapshotStore(CapabilitySnapshotStore):
    """Persist snapshots through the existing durable_record table."""

    def get(self, key: tuple[str, str, str, str, str]) -> CapabilitySnapshot | None:
        doc_id = _key_id(key)
        for _, row_id, _, payload, _ in list_durable(_CAPABILITY_KIND):
            if row_id != doc_id:
                continue
            try:
                return CapabilitySnapshot.from_dict(payload)
            except (TypeError, ValueError):
                return None
        return None

    def put(self, snapshot: CapabilitySnapshot) -> None:
        upsert_durable(
            kind=_CAPABILITY_KIND,
            doc_id=_key_id(snapshot.key),
            owner_user_id=_OWNER,
            payload=snapshot.to_dict(),
        )


class SqlAlchemyAttemptLedger(AttemptLedger):
    """Persist each provider attempt as an immutable durable record."""

    def record(self, record: AttemptRecord) -> None:
        doc_id = record.attempt.attempt_id
        existing = self.get(doc_id)
        if existing is not None:
            if existing.attempt != record.attempt or existing.request_id != record.request_id:
                raise ValueError(f"attempt_id already recorded: {doc_id}")
            return
        upsert_durable(
            kind=_ATTEMPT_KIND,
            doc_id=doc_id,
            owner_user_id=_OWNER,
            payload=_record_payload(record),
        )

    def get(self, attempt_id: str) -> AttemptRecord | None:
        for _, doc_id, _, payload, _ in list_durable(_ATTEMPT_KIND):
            if doc_id != attempt_id:
                continue
            try:
                return _record_from_payload(payload)
            except (TypeError, ValueError, KeyError):
                return None
        return None

    def list_for_request(self, request_id: str) -> Sequence[AttemptRecord]:
        records: list[AttemptRecord] = []
        for _, _, _, payload, _ in list_durable(_ATTEMPT_KIND):
            if payload.get("request_id") != request_id:
                continue
            try:
                records.append(_record_from_payload(payload))
            except (TypeError, ValueError, KeyError):
                continue
        return tuple(records)


class SqlAlchemyBudgetLedger(RequestBudgetLedger):
    """Persist request reservations and cost settlement through durable_record."""

    def reserve(self, request_id: str, limit_usd: Decimal) -> BudgetRecord:
        existing = self.get(request_id)
        if existing is not None:
            return existing
        if limit_usd < 0:
            raise ValueError("budget limit must be non-negative")
        record = BudgetRecord(
            request_id=request_id,
            limit_usd=limit_usd,
            reserved_usd=limit_usd,
        )
        self._put(record)
        return record

    def settle(self, request_id: str, actual_usd: Decimal) -> BudgetRecord:
        record = self.get(request_id)
        if record is None:
            raise KeyError(request_id)
        if actual_usd < 0:
            raise ValueError("actual cost must be non-negative")
        if actual_usd > record.limit_usd:
            raise ModelBudgetExceeded(
                f"request cost {actual_usd} exceeds limit {record.limit_usd}"
            )
        settled = BudgetRecord(
            request_id=request_id,
            limit_usd=record.limit_usd,
            reserved_usd=record.reserved_usd,
            actual_usd=actual_usd,
        )
        self._put(settled)
        return settled

    def get(self, request_id: str) -> BudgetRecord | None:
        for _, doc_id, _, payload, _ in list_durable("llm_budget"):
            if doc_id != request_id:
                continue
            return BudgetRecord(
                request_id=str(payload["request_id"]),
                limit_usd=Decimal(str(payload["limit_usd"])),
                reserved_usd=Decimal(str(payload["reserved_usd"])),
                actual_usd=(
                    Decimal(str(payload["actual_usd"]))
                    if payload.get("actual_usd") is not None
                    else None
                ),
            )
        return None

    def _put(self, record: BudgetRecord) -> None:
        upsert_durable(
            kind="llm_budget",
            doc_id=record.request_id,
            owner_user_id=_OWNER,
            payload={
                "request_id": record.request_id,
                "limit_usd": str(record.limit_usd),
                "reserved_usd": str(record.reserved_usd),
                "actual_usd": (
                    str(record.actual_usd) if record.actual_usd is not None else None
                ),
            },
        )


def _key_id(key: tuple[str, str, str, str, str]) -> str:
    encoded = json.dumps(key, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _record_payload(record: AttemptRecord) -> dict[str, Any]:
    attempt = record.attempt
    return {
        "request_id": record.request_id,
        "role": record.role,
        "recorded_at": record.recorded_at.isoformat(),
        "attempt": {
            "attempt_id": attempt.attempt_id,
            "transport": attempt.transport,
            "model": attempt.model,
            "dispatch_state": attempt.dispatch_state.value,
            "provider_request_id": attempt.provider_request_id,
            "usage": attempt.usage.to_dict() if attempt.usage is not None else None,
            "cost_reserved": (
                str(attempt.cost_reserved) if attempt.cost_reserved is not None else None
            ),
            "cost_actual": str(attempt.cost_actual) if attempt.cost_actual is not None else None,
            "terminal_status": attempt.terminal_status,
        },
    }


def _record_from_payload(payload: dict[str, Any]) -> AttemptRecord:
    raw_attempt = payload["attempt"]
    raw_usage = raw_attempt.get("usage")
    usage = TokenUsage(**raw_usage) if isinstance(raw_usage, dict) else None
    attempt = AttemptMeta(
        attempt_id=str(raw_attempt["attempt_id"]),
        transport=str(raw_attempt["transport"]),
        model=str(raw_attempt["model"]),
        dispatch_state=DispatchState(str(raw_attempt["dispatch_state"])),
        provider_request_id=(
            str(raw_attempt["provider_request_id"])
            if raw_attempt.get("provider_request_id") is not None
            else None
        ),
        usage=usage,
        cost_reserved=_decimal_or_none(raw_attempt.get("cost_reserved")),
        cost_actual=_decimal_or_none(raw_attempt.get("cost_actual")),
        terminal_status=str(raw_attempt.get("terminal_status") or "unknown"),
    )
    return AttemptRecord(
        request_id=str(payload["request_id"]),
        role=str(payload["role"]),
        attempt=attempt,
        recorded_at=datetime.fromisoformat(str(payload["recorded_at"])),
    )


def _decimal_or_none(value: object) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))
