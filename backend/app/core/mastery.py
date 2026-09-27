"""In-memory mastery evidence + projection + outbox (T5.3 scaffold).

Simulates 01 §7.4 transaction order in-process:
write evidence → update projection (+ optional review placeholder) →
append outbox (committed) → publish only after commit.

Not durable / not multi-instance safe. No Alembic yet.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import replace
from typing import TypeVar

from app.domain.mastery.models import (
    MasteryEvidence,
    MasteryOutboxEvent,
    NodeMasteryProjection,
    ReviewItemPlaceholder,
)

T = TypeVar("T")


class MasteryEvidenceStore:
    """Append-only mastery_evidence log (no in-place mutation of history)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_id: dict[str, MasteryEvidence] = {}
        self._order: list[str] = []

    def append(self, evidence: MasteryEvidence) -> MasteryEvidence:
        with self._lock:
            if evidence.id in self._by_id:
                raise ValueError(f"mastery_evidence id already exists: {evidence.id}")
            stored = replace(evidence)
            self._by_id[evidence.id] = stored
            self._order.append(evidence.id)
            return replace(stored)

    def get(self, evidence_id: str) -> MasteryEvidence | None:
        with self._lock:
            item = self._by_id.get(evidence_id)
            return replace(item) if item is not None else None

    def list_for_node(
        self, user_id: str, node_id: str, goal_id: str | None = None
    ) -> list[MasteryEvidence]:
        with self._lock:
            return [
                replace(self._by_id[eid])
                for eid in self._order
                if (row := self._by_id[eid]).user_id == user_id
                and row.node_id == node_id
                and row.goal_id == goal_id
            ]

    def list_for_user(self, user_id: str) -> list[MasteryEvidence]:
        with self._lock:
            return [
                replace(self._by_id[eid])
                for eid in self._order
                if self._by_id[eid].user_id == user_id
            ]

    def delete_for_user(self, user_id: str) -> int:
        with self._lock:
            keep_order: list[str] = []
            removed = 0
            for eid in self._order:
                if self._by_id[eid].user_id == user_id:
                    del self._by_id[eid]
                    removed += 1
                else:
                    keep_order.append(eid)
            self._order = keep_order
            return removed

    def delete_for_goal(self, goal_id: str) -> int:
        with self._lock:
            keep_order: list[str] = []
            removed = 0
            for evidence_id in self._order:
                row = self._by_id[evidence_id]
                if row.goal_id == goal_id:
                    del self._by_id[evidence_id]
                    removed += 1
                else:
                    keep_order.append(evidence_id)
            self._order = keep_order
            return removed

    def clear(self) -> None:
        with self._lock:
            self._by_id.clear()
            self._order.clear()


class MasteryProjectionStore:
    """Latest node_mastery projection per (user_id, node_id)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_key: dict[tuple[str, str, str], NodeMasteryProjection] = {}

    def upsert(self, projection: NodeMasteryProjection) -> NodeMasteryProjection:
        with self._lock:
            key = (projection.user_id, projection.goal_id or "", projection.node_id)
            existing = self._by_key.get(key)
            version = (existing.version + 1) if existing is not None else projection.version
            # Preserve authoritative mastered from projector; skip always OFF.
            stored = replace(projection, version=version, skip_allowed=False)
            self._by_key[key] = stored
            return replace(stored)

    def get(
        self, user_id: str, node_id: str, goal_id: str | None = None
    ) -> NodeMasteryProjection | None:
        with self._lock:
            item = self._by_key.get((user_id, goal_id or "", node_id))
            return replace(item) if item is not None else None

    def list_for_user(self, user_id: str) -> list[NodeMasteryProjection]:
        with self._lock:
            return [
                replace(p)
                for (uid, _goal, _node), p in sorted(self._by_key.items(), key=lambda kv: kv[0][2])
                if uid == user_id
            ]

    def list_for_goal(self, user_id: str, goal_id: str) -> list[NodeMasteryProjection]:
        with self._lock:
            return [
                replace(p)
                for (uid, gid, _node), p in self._by_key.items()
                if uid == user_id and gid == goal_id
            ]

    def delete_for_goal(self, goal_id: str) -> int:
        with self._lock:
            keys = [k for k, p in self._by_key.items() if p.goal_id == goal_id]
            for key in keys:
                del self._by_key[key]
            return len(keys)

    def delete_for_user(self, user_id: str) -> int:
        with self._lock:
            keys = [k for k in self._by_key if k[0] == user_id]
            for k in keys:
                del self._by_key[k]
            return len(keys)

    def clear(self) -> None:
        with self._lock:
            self._by_key.clear()


class ReviewItemStore:
    """Placeholder review_item rows — never enqueued for skip in provisional era."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_id: dict[str, ReviewItemPlaceholder] = {}

    def put(self, item: ReviewItemPlaceholder) -> ReviewItemPlaceholder:
        with self._lock:
            stored = replace(item, enqueued=False)
            self._by_id[item.id] = stored
            return replace(stored)

    def list_for_user(self, user_id: str) -> list[ReviewItemPlaceholder]:
        with self._lock:
            return [replace(i) for i in self._by_id.values() if i.user_id == user_id]

    def list_for_goal(self, user_id: str, goal_id: str) -> list[ReviewItemPlaceholder]:
        with self._lock:
            return [
                replace(i)
                for i in self._by_id.values()
                if i.user_id == user_id and i.goal_id == goal_id
            ]

    def delete_for_goal(self, goal_id: str) -> int:
        with self._lock:
            ids = [iid for iid, item in self._by_id.items() if item.goal_id == goal_id]
            for item_id in ids:
                del self._by_id[item_id]
            return len(ids)

    def delete_for_user(self, user_id: str) -> int:
        with self._lock:
            ids = [iid for iid, i in self._by_id.items() if i.user_id == user_id]
            for iid in ids:
                del self._by_id[iid]
            return len(ids)

    def clear(self) -> None:
        with self._lock:
            self._by_id.clear()


class MasteryOutboxStore:
    """Process-local outbox: append as uncommitted → commit → publish."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_id: dict[str, MasteryOutboxEvent] = {}
        self._order: list[str] = []
        self._published: list[MasteryOutboxEvent] = []

    def append_pending(self, event: MasteryOutboxEvent) -> MasteryOutboxEvent:
        with self._lock:
            stored = replace(event, committed=False, published=False)
            self._by_id[event.id] = stored
            self._order.append(event.id)
            return replace(stored)

    def commit(self, event_id: str) -> MasteryOutboxEvent:
        with self._lock:
            event = self._by_id.get(event_id)
            if event is None:
                raise KeyError(event_id)
            stored = replace(event, committed=True)
            self._by_id[event_id] = stored
            return replace(stored)

    def publish_committed(self, event_id: str) -> MasteryOutboxEvent:
        """Publish only after commit — raises if not committed (ADR-008)."""
        with self._lock:
            event = self._by_id.get(event_id)
            if event is None:
                raise KeyError(event_id)
            if not event.committed:
                raise RuntimeError(
                    "refuse publish of uncommitted mastery outbox event "
                    f"(id={event_id})"
                )
            stored = replace(event, published=True)
            self._by_id[event_id] = stored
            self._published.append(replace(stored))
            return replace(stored)

    def list_published(self) -> list[MasteryOutboxEvent]:
        with self._lock:
            return [replace(e) for e in self._published]

    def list_all(self) -> list[MasteryOutboxEvent]:
        with self._lock:
            return [replace(self._by_id[eid]) for eid in self._order]

    def clear(self) -> None:
        with self._lock:
            self._by_id.clear()
            self._order.clear()
            self._published.clear()


class MasteryProjectionUnit:
    """Bundled stores + in-memory transaction helper."""

    def __init__(self) -> None:
        self.evidence = MasteryEvidenceStore()
        self.projections = MasteryProjectionStore()
        self.review_items = ReviewItemStore()
        self.outbox = MasteryOutboxStore()
        self._tx_lock = threading.Lock()

    def clear(self) -> None:
        self.evidence.clear()
        self.projections.clear()
        self.review_items.clear()
        self.outbox.clear()


_mastery_unit = MasteryProjectionUnit()


def get_mastery_unit() -> MasteryProjectionUnit:
    return _mastery_unit


def reset_mastery_stores_for_tests(
    unit: MasteryProjectionUnit | None = None,
) -> MasteryProjectionUnit:
    global _mastery_unit
    if unit is not None:
        _mastery_unit = unit
    else:
        _mastery_unit.clear()
    return _mastery_unit


def run_in_mastery_transaction(
    unit: MasteryProjectionUnit,
    fn: Callable[[], T],
) -> T:
    """Serialize a write→project→outbox commit under one lock (process-local)."""
    with unit._tx_lock:
        return fn()
