from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast

import pytest

from app.adapters.db import llm_ledger
from app.adapters.db.engine import init_engine, reset_engine_for_tests
from app.adapters.db.llm_ledger import (
    SqlAlchemyAttemptLedger,
    SqlAlchemyBudgetLedger,
    SqlAlchemyCapabilitySnapshotStore,
)
from app.contracts.model_outputs import ProviderCapabilities
from app.ports.attempt_ledger import AttemptRecord
from app.ports.model_capabilities import CapabilitySnapshot, endpoint_fingerprint
from app.ports.model_gateway import TokenUsage
from app.ports.model_transport import AttemptMeta, DispatchState


def test_durable_adapters_round_trip_without_response_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows: dict[tuple[str, str], dict[str, Any]] = {}

    def put(
        *,
        kind: str,
        doc_id: str,
        owner_user_id: str,
        payload: dict[str, Any],
        content: bytes | None = None,
    ) -> None:
        rows[(kind, doc_id)] = payload

    def list_rows(
        kind: str | None = None,
    ) -> list[tuple[str, str, str, dict[str, Any], bytes | None]]:
        return [
            (row_kind, doc_id, "system", payload, None)
            for (row_kind, doc_id), payload in rows.items()
            if kind is None or row_kind == kind
        ]

    monkeypatch.setattr(llm_ledger, "upsert_durable", put)
    monkeypatch.setattr(llm_ledger, "list_durable", list_rows)

    now = datetime(2026, 9, 25, tzinfo=UTC)
    snapshot = CapabilitySnapshot(
        provider="openai",
        model="deepseek-flash",
        endpoint_fingerprint=endpoint_fingerprint("https://provider.invalid/v1"),
        transport="litellm",
        litellm_version="1.102.1",
        capabilities=ProviderCapabilities(json_object=True),
        probed_at=now,
        evidence_version="probe-v1",
        expires_at=datetime(2026, 10, 1, tzinfo=UTC),
    )
    snapshots = SqlAlchemyCapabilitySnapshotStore()
    snapshots.put(snapshot)
    assert snapshots.get(snapshot.key) == snapshot

    record = AttemptRecord(
        request_id="request-1",
        role="diagnostic_followup",
        attempt=AttemptMeta(
            attempt_id="attempt-1",
            transport="litellm",
            model="deepseek-flash",
            dispatch_state=DispatchState.COMPLETED,
            provider_request_id="provider-1",
            usage=TokenUsage(2, 3, 5),
            terminal_status="completed",
        ),
        recorded_at=now,
    )
    attempts = SqlAlchemyAttemptLedger()
    attempts.record(record)
    restored = attempts.get("attempt-1")
    assert restored is not None
    assert restored.attempt.usage == TokenUsage(2, 3, 5)
    assert attempts.list_for_request("request-1") == (record,)
    assert all("content" not in payload for payload in rows.values())

    budgets = SqlAlchemyBudgetLedger()
    reserved = budgets.reserve("request-1", Decimal("0.01"))
    settled = budgets.settle("request-1", Decimal("0.004"))
    assert reserved.reserved_usd == Decimal("0.01")
    assert settled.actual_usd == Decimal("0.004")

    accumulated = budgets.settle("request-1", Decimal("0.007"))
    assert accumulated.actual_usd == Decimal("0.007")


def test_durable_adapters_round_trip_through_sqlalchemy(tmp_path: Any) -> None:
    from app.adapters.db.models import DurableRecord

    database_url = f"sqlite:///{tmp_path / 'llm-ledger.db'}"
    engine = init_engine(database_url)
    assert engine is not None
    try:
        table = cast(Any, DurableRecord.__table__)
        table.create(engine)
        now = datetime(2026, 9, 25, tzinfo=UTC)
        snapshot = CapabilitySnapshot(
            provider="anthropic",
            model="claude-test",
            endpoint_fingerprint=endpoint_fingerprint("https://provider.invalid/v1"),
            transport="litellm",
            litellm_version="1.102.1",
            capabilities=ProviderCapabilities(json_object=True),
            probed_at=now,
            evidence_version="probe-v1",
            expires_at=datetime(2026, 10, 1, tzinfo=UTC),
        )
        snapshots = SqlAlchemyCapabilitySnapshotStore()
        snapshots.put(snapshot)
        assert snapshots.get(snapshot.key) == snapshot

        record = AttemptRecord(
            request_id="sql-request-1",
            role="diagnostic_followup",
            attempt=AttemptMeta(
                attempt_id="sql-attempt-1",
                transport="litellm",
                model="claude-test",
                dispatch_state=DispatchState.COMPLETED,
                provider_request_id="provider-sql-1",
                usage=TokenUsage(2, 3, 5),
                terminal_status="completed",
            ),
            recorded_at=now,
        )
        attempts = SqlAlchemyAttemptLedger()
        attempts.record(record)
        assert attempts.get("sql-attempt-1") == record

        budgets = SqlAlchemyBudgetLedger()
        budgets.reserve("sql-request-1", Decimal("0.01"))
        assert budgets.settle("sql-request-1", Decimal("0.004")).actual_usd == Decimal(
            "0.004"
        )
        assert budgets.settle("sql-request-1", Decimal("0.007")).actual_usd == Decimal(
            "0.007"
        )
    finally:
        reset_engine_for_tests()
