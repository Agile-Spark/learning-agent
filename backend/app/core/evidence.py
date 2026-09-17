"""In-memory provisional EvidenceStore (T5.1/T5.2 candidates; no mastery)."""

from __future__ import annotations

import threading
from dataclasses import replace

from app.domain.assessment.models import EvidenceCandidate


class EvidenceStore:
    """Process-local store for provisional layer evidence candidates.

    Does **not** update mastery projections (T5.3). ``mastered`` is always false
    on candidates written here. Layers: can_do | can_explain | can_transfer.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_id: dict[str, EvidenceCandidate] = {}
        self._by_run: dict[str, str] = {}

    def put(self, candidate: EvidenceCandidate) -> EvidenceCandidate:
        with self._lock:
            stored = replace(candidate)
            self._by_id[candidate.id] = stored
            if candidate.practice_run_id:
                self._by_run[candidate.practice_run_id] = candidate.id
            return replace(stored)

    def get(self, evidence_id: str) -> EvidenceCandidate | None:
        with self._lock:
            item = self._by_id.get(evidence_id)
            return replace(item) if item is not None else None

    def get_by_run(self, practice_run_id: str) -> EvidenceCandidate | None:
        with self._lock:
            eid = self._by_run.get(practice_run_id)
            if eid is None:
                return None
            item = self._by_id.get(eid)
            return replace(item) if item is not None else None

    def list_for_user(self, user_id: str) -> list[EvidenceCandidate]:
        with self._lock:
            return [
                replace(c)
                for c in self._by_id.values()
                if c.user_id == user_id
            ]

    def list_by_layer(
        self,
        layer: str,
        *,
        user_id: str | None = None,
        goal_id: str | None = None,
    ) -> list[EvidenceCandidate]:
        with self._lock:
            out: list[EvidenceCandidate] = []
            for c in self._by_id.values():
                if c.layer != layer:
                    continue
                if user_id is not None and c.user_id != user_id:
                    continue
                if goal_id is not None and c.goal_id != goal_id:
                    continue
                out.append(replace(c))
            return out

    def list_can_do_candidates(
        self,
        *,
        user_id: str | None = None,
        goal_id: str | None = None,
    ) -> list[EvidenceCandidate]:
        return self.list_by_layer("can_do", user_id=user_id, goal_id=goal_id)

    def clear(self) -> None:
        with self._lock:
            self._by_id.clear()
            self._by_run.clear()


_evidence_store = EvidenceStore()


def get_evidence_store() -> EvidenceStore:
    return _evidence_store


def reset_evidence_store_for_tests(
    store: EvidenceStore | None = None,
) -> EvidenceStore:
    global _evidence_store
    if store is not None:
        _evidence_store = store
    else:
        _evidence_store.clear()
    return _evidence_store
