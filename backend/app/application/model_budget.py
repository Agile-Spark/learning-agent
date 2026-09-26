"""Per-request model budget reservation and usage-cost reconciliation."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_UP, Decimal
from typing import Protocol

from app.ports.model_gateway import TokenUsage


@dataclass(frozen=True, slots=True)
class CostRates:
    prompt_usd_per_1k: Decimal
    completion_usd_per_1k: Decimal

    def cost(self, usage: TokenUsage) -> Decimal:
        prompt = Decimal(usage.prompt_tokens) * self.prompt_usd_per_1k / Decimal(1000)
        completion = (
            Decimal(usage.completion_tokens)
            * self.completion_usd_per_1k
            / Decimal(1000)
        )
        return (prompt + completion).quantize(Decimal("0.000001"), rounding=ROUND_UP)


@dataclass(frozen=True, slots=True)
class BudgetRecord:
    request_id: str
    limit_usd: Decimal
    reserved_usd: Decimal
    actual_usd: Decimal | None = None


class ModelBudgetExceeded(RuntimeError):
    """Raised when reconciled usage exceeds the request budget."""


class RequestBudgetLedger(Protocol):
    def reserve(self, request_id: str, limit_usd: Decimal) -> BudgetRecord: ...

    def get(self, request_id: str) -> BudgetRecord | None: ...

    def settle(self, request_id: str, actual_usd: Decimal) -> BudgetRecord: ...


class InMemoryRequestBudgetLedger:
    """Deterministic reservation book for local and pre-gray validation."""

    def __init__(self) -> None:
        self._records: dict[str, BudgetRecord] = {}

    def reserve(self, request_id: str, limit_usd: Decimal) -> BudgetRecord:
        if limit_usd < 0:
            raise ValueError("budget limit must be non-negative")
        existing = self._records.get(request_id)
        if existing is not None:
            return existing
        record = BudgetRecord(
            request_id=request_id,
            limit_usd=limit_usd,
            reserved_usd=limit_usd,
        )
        self._records[request_id] = record
        return record

    def settle(self, request_id: str, actual_usd: Decimal) -> BudgetRecord:
        record = self._records.get(request_id)
        if record is None:
            raise KeyError(request_id)
        if actual_usd < 0:
            raise ValueError("actual cost must be non-negative")
        if actual_usd > record.limit_usd:
            raise ModelBudgetExceeded(
                f"request cost {actual_usd} exceeds limit {record.limit_usd}"
            )
        settled = BudgetRecord(
            request_id=record.request_id,
            limit_usd=record.limit_usd,
            reserved_usd=record.reserved_usd,
            actual_usd=actual_usd,
        )
        self._records[request_id] = settled
        return settled

    def get(self, request_id: str) -> BudgetRecord | None:
        return self._records.get(request_id)
