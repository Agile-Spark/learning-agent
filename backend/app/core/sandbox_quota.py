"""Sandbox quota gate (云舟 T6.1 MVP placeholders — in-process counters)."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import UTC, date, datetime

from app.core.config import Settings, get_settings
from app.core.errors import AppError


def _today() -> date:
    return datetime.now(UTC).date()


@dataclass
class QuotaSnapshot:
    user_runs_today: int
    global_runs_today: int
    user_in_flight: int


class SandboxQuotaGate:
    """MVP in-memory quota. Authoritative PG counters arrive with real Job table."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._day: date = _today()
        self._global_runs = 0
        self._user_runs: dict[str, int] = {}
        self._user_in_flight: dict[str, int] = {}

    def _cfg(self) -> Settings:
        return self._settings or get_settings()

    def _rollover_locked(self) -> None:
        today = _today()
        if today != self._day:
            self._day = today
            self._global_runs = 0
            self._user_runs.clear()

    def snapshot(self, user_id: str) -> QuotaSnapshot:
        with self._lock:
            self._rollover_locked()
            return QuotaSnapshot(
                user_runs_today=self._user_runs.get(user_id, 0),
                global_runs_today=self._global_runs,
                user_in_flight=self._user_in_flight.get(user_id, 0),
            )

    def check_and_reserve(self, user_id: str, *, quota_units: int = 1) -> None:
        """Raise QUOTA_EXCEEDED or pass and increment counters."""
        cfg = self._cfg()
        with self._lock:
            self._rollover_locked()
            user_count = self._user_runs.get(user_id, 0)
            in_flight = self._user_in_flight.get(user_id, 0)
            if in_flight >= cfg.sandbox_quota_user_concurrent:
                raise AppError(
                    code="QUOTA_EXCEEDED",
                    message="Sandbox concurrent run quota exceeded",
                    status_code=429,
                    details={
                        "dimension": "user_concurrent",
                        "limit": cfg.sandbox_quota_user_concurrent,
                        "current": in_flight,
                    },
                )
            if user_count + quota_units > cfg.sandbox_quota_user_runs_per_day:
                raise AppError(
                    code="QUOTA_EXCEEDED",
                    message="Sandbox daily per-user run quota exceeded",
                    status_code=429,
                    details={
                        "dimension": "user_runs_per_day",
                        "limit": cfg.sandbox_quota_user_runs_per_day,
                        "current": user_count,
                    },
                )
            if self._global_runs + quota_units > cfg.sandbox_quota_global_runs_per_day:
                raise AppError(
                    code="QUOTA_EXCEEDED",
                    message="Sandbox daily global run quota exceeded",
                    status_code=429,
                    details={
                        "dimension": "global_runs_per_day",
                        "limit": cfg.sandbox_quota_global_runs_per_day,
                        "current": self._global_runs,
                    },
                )
            self._user_runs[user_id] = user_count + quota_units
            self._global_runs += quota_units
            self._user_in_flight[user_id] = in_flight + 1

    def release_in_flight(self, user_id: str) -> None:
        with self._lock:
            cur = self._user_in_flight.get(user_id, 0)
            if cur <= 1:
                self._user_in_flight.pop(user_id, None)
            else:
                self._user_in_flight[user_id] = cur - 1

    def delete_for_user(self, user_id: str) -> None:
        with self._lock:
            self._user_runs.pop(user_id, None)
            self._user_in_flight.pop(user_id, None)

    def clear(self) -> None:
        with self._lock:
            self._day = _today()
            self._global_runs = 0
            self._user_runs.clear()
            self._user_in_flight.clear()


_quota_gate = SandboxQuotaGate()


def get_sandbox_quota_gate() -> SandboxQuotaGate:
    return _quota_gate


def reset_sandbox_quota_gate_for_tests(
    gate: SandboxQuotaGate | None = None,
) -> SandboxQuotaGate:
    global _quota_gate
    if gate is not None:
        _quota_gate = gate
    else:
        _quota_gate = SandboxQuotaGate()
        _quota_gate.clear()
    return _quota_gate
