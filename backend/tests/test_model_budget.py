from __future__ import annotations

from decimal import Decimal

import pytest

from app.application.model_budget import (
    CostRates,
    InMemoryRequestBudgetLedger,
    ModelBudgetExceeded,
)
from app.ports.model_gateway import TokenUsage


def test_cost_rates_reconcile_usage() -> None:
    rates = CostRates(
        prompt_usd_per_1k=Decimal("0.001"),
        completion_usd_per_1k=Decimal("0.002"),
    )

    assert rates.cost(TokenUsage(100, 50, 150)) == Decimal("0.000200")


def test_budget_reserves_once_and_settles_actual_cost() -> None:
    ledger = InMemoryRequestBudgetLedger()
    first = ledger.reserve("request-1", Decimal("0.01"))
    second = ledger.reserve("request-1", Decimal("0.01"))

    assert first == second
    settled = ledger.settle("request-1", Decimal("0.004"))
    assert settled.actual_usd == Decimal("0.004")


def test_budget_rejects_actual_cost_above_limit() -> None:
    ledger = InMemoryRequestBudgetLedger()
    ledger.reserve("request-1", Decimal("0.01"))

    with pytest.raises(ModelBudgetExceeded):
        ledger.settle("request-1", Decimal("0.011"))


def test_budget_settlement_accumulates_cost_for_same_request() -> None:
    ledger = InMemoryRequestBudgetLedger()
    ledger.reserve("request-1", Decimal("0.01"))

    first = ledger.settle("request-1", Decimal("0.004"))
    current = ledger.get("request-1")
    assert current is not None
    assert current.actual_usd is not None
    second = ledger.settle("request-1", current.actual_usd + Decimal("0.003"))

    assert first.actual_usd == Decimal("0.004")
    assert second.actual_usd == Decimal("0.007")
