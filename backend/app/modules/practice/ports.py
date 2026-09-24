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


class PracticeSnapshotContentPort(Protocol):
    """受信任 Worker 使用的固定快照内容读取能力。"""

    def read_fixed_snapshot_content(
        self,
        *,
        owner_user_id: str,
        practice_id: str,
        snapshot_id: str,
        snapshot_hash: str,
    ) -> str: ...
