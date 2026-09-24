"""Stable read and execution policy contracts for fixed practice snapshots."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class FixedSnapshot:
    practice_id: str
    snapshot_id: str
    snapshot_hash: str
    owner_user_id: str
    language: str


class PracticeSnapshotPort(Protocol):
    def resolve_fixed_snapshot(
        self,
        *,
        owner_user_id: str,
        practice_id: str,
        snapshot_id: str,
        snapshot_hash: str,
    ) -> FixedSnapshot: ...
