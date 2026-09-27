"""Mastery projection application service (T5.3 authoritative · frozen).

Provides ``project_mastery_from_evidence`` / ``replay_projection`` with
in-process transaction ordering (01 §7.4). Does **not** write through
classroom ``MemoryMasteryStore``; classroom paths stay mastery-free unless
a separate product wiring lands.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace
from typing import Any

from app.core.evidence import EvidenceStore, get_evidence_store
from app.core.mastery import (
    MasteryProjectionUnit,
    get_mastery_unit,
    run_in_mastery_transaction,
)
from app.domain.assessment.models import (
    ERROR_MASTERY_LOW_CONFIDENCE,
    LAYER_CAN_EXPLAIN,
    LAYER_CAN_TRANSFER,
    EvidenceCandidate,
)
from app.domain.mastery.models import (
    ADVISORY_PROVISIONAL,
    ALGORITHM_STATE,
    ALGORITHM_VERSION,
    EVENT_MASTERY_PROJECTION_UPDATED,
    LAYER_WEIGHTS,
    STATUS_MASTERED,
    T_E,
    MasteryEvidence,
    MasteryOutboxEvent,
    NodeMasteryProjection,
    ReviewItemPlaceholder,
    utc_now,
)
from app.domain.mastery.projector import (
    assert_no_forbidden_copy,
    evidence_eligible_for_positive_projection,
    project_fingerprint,
    project_from_evidence,
)


def new_mastery_evidence_id() -> str:
    return f"mev_{secrets.token_urlsafe(12)}"


def new_outbox_id() -> str:
    return f"obx_{secrets.token_urlsafe(12)}"


def new_review_item_id() -> str:
    return f"rev_{secrets.token_urlsafe(10)}"


def candidate_to_mastery_evidence(
    candidate: EvidenceCandidate,
    *,
    evidence_id: str | None = None,
    item_id: str | None = None,
    course_version: str | None = None,
    locked_course_version: str | None = None,
    help_pending_retest: bool = False,
) -> MasteryEvidence:
    """Map T5.1/T5.2 EvidenceCandidate → append-only mastery_evidence row."""
    if not candidate.user_id or not candidate.node_id:
        raise ValueError("EvidenceCandidate requires user_id and node_id for projection")
    weight = float(LAYER_WEIGHTS.get(candidate.layer, 0.0))
    refs = candidate.evidence_refs
    if candidate.practice_run_id:
        refs = (*refs, f"practice_run:{candidate.practice_run_id}")
    resolved_item = item_id or candidate.practice_id
    return MasteryEvidence(
        id=evidence_id or new_mastery_evidence_id(),
        user_id=candidate.user_id,
        node_id=candidate.node_id,
        layer=candidate.layer,
        refs=refs,
        weight=weight,
        algorithm_version=candidate.algorithm_version or ALGORITHM_VERSION,
        status=candidate.status or "provisional",
        source_candidate_id=candidate.id,
        confidence=candidate.confidence,
        reason_codes=candidate.reason_codes,
        goal_id=candidate.goal_id,
        thread_id=candidate.thread_id,
        practice_run_id=candidate.practice_run_id,
        item_id=resolved_item,
        course_version=course_version,
        locked_course_version=locked_course_version,
        help_pending_retest=help_pending_retest,
        created_at=candidate.created_at,
    )


@dataclass(frozen=True, slots=True)
class MasteryProjectionResult:
    """Outcome of a projection transaction."""

    projection: NodeMasteryProjection
    evidence_written: tuple[MasteryEvidence, ...]
    outbox_event: MasteryOutboxEvent | None
    review_item: ReviewItemPlaceholder | None
    skipped_positive_update: bool
    error_code: str | None
    published: bool

    def to_dict(self) -> dict[str, Any]:
        proj = self.projection
        return {
            "projection": proj.to_dict(),
            "evidence_written": [e.to_dict() for e in self.evidence_written],
            "outbox_event": self.outbox_event.to_dict() if self.outbox_event else None,
            "review_item": self.review_item.to_dict() if self.review_item else None,
            "skipped_positive_update": self.skipped_positive_update,
            "error_code": self.error_code,
            "published": self.published,
            "mastered": proj.mastered,
            "skip_allowed": False,
        }


class MasteryService:
    """Callable projection API for practice/assessment paths (not classroom turns)."""

    def __init__(
        self,
        unit: MasteryProjectionUnit | None = None,
        evidence_store: EvidenceStore | None = None,
    ) -> None:
        self._unit_override = unit
        self._candidates_override = evidence_store

    @property
    def _unit(self) -> MasteryProjectionUnit:
        return self._unit_override if self._unit_override is not None else get_mastery_unit()

    @property
    def _candidates(self) -> EvidenceStore:
        return (
            self._candidates_override
            if self._candidates_override is not None
            else get_evidence_store()
        )

    @property
    def unit(self) -> MasteryProjectionUnit:
        return self._unit

    def list_projections(
        self, user_id: str, *, goal_id: str | None = None
    ) -> list[NodeMasteryProjection]:
        if goal_id is not None:
            return self._unit.projections.list_for_goal(user_id, goal_id)
        return self._unit.projections.list_for_user(user_id)

    def get_projection(
        self, user_id: str, node_id: str, *, goal_id: str | None = None
    ) -> NodeMasteryProjection | None:
        return self._unit.projections.get(user_id, node_id, goal_id)

    def project_mastery_from_evidence(
        self,
        *,
        user_id: str,
        node_id: str,
        goal_id: str | None = None,
        candidates: list[EvidenceCandidate] | None = None,
        evidence_rows: list[MasteryEvidence] | None = None,
        create_review_placeholder: bool = True,
        publish: bool = True,
        layer_weights: dict[str, float] | None = None,
    ) -> MasteryProjectionResult:
        """Write evidence → project → outbox; publish only after commit.

        Low-confidence / rule-conflict candidates are appended for audit but do
        **not** drive positive dimensions (MASTERY_LOW_CONFIDENCE when all new
        rows are ineligible and no prior positive layers exist).
        """
        incoming: list[MasteryEvidence] = []
        for cand in candidates or []:
            incoming.append(candidate_to_mastery_evidence(cand))
        for row in evidence_rows or []:
            if row.user_id != user_id or row.node_id != node_id:
                raise ValueError("evidence_rows must match user_id/node_id")
            incoming.append(row)

        scoped_goal_ids = {row.goal_id for row in incoming if row.goal_id is not None}
        if goal_id is None and len(scoped_goal_ids) == 1:
            goal_id = next(iter(scoped_goal_ids))
        if goal_id is not None and any(row.goal_id != goal_id for row in incoming):
            raise ValueError("evidence_rows must belong to the requested goal")

        low_conf_only = False
        if incoming:
            eligible_new = [
                e for e in incoming if evidence_eligible_for_positive_projection(e)
            ]
            if not eligible_new:
                low_conf_only = any(
                    e.layer in {LAYER_CAN_EXPLAIN, LAYER_CAN_TRANSFER}
                    and (
                        e.confidence is None
                        or e.confidence != e.confidence
                        or e.confidence < T_E
                        or e.confidence > 1.0
                        or e.confidence < 0.0
                    )
                    for e in incoming
                )

        def _tx() -> MasteryProjectionResult:
            written: list[MasteryEvidence] = []
            for row in incoming:
                written.append(self._unit.evidence.append(row))

            all_rows = self._unit.evidence.list_for_node(user_id, node_id, goal_id)
            existing = self._unit.projections.get(user_id, node_id, goal_id)
            next_version = (existing.version + 1) if existing is not None else 1
            projection = project_from_evidence(
                user_id=user_id,
                node_id=node_id,
                evidence_rows=all_rows,
                version=next_version,
                layer_weights=layer_weights,
            )
            projection = replace(projection, goal_id=goal_id, skip_allowed=False)
            assert_no_forbidden_copy(projection.display_status)
            assert_no_forbidden_copy(ADVISORY_PROVISIONAL)

            skipped = bool(incoming) and not any(
                evidence_eligible_for_positive_projection(e) for e in incoming
            )
            error_code: str | None = None
            if skipped and low_conf_only and not projection.layers_met:
                error_code = ERROR_MASTERY_LOW_CONFIDENCE

            stored = self._unit.projections.upsert(projection)

            review: ReviewItemPlaceholder | None = None
            if create_review_placeholder and (
                stored.mastered or stored.status == STATUS_MASTERED
            ):
                # Review placeholder only — enqueued stays False (no skip queue).
                review = self._unit.review_items.put(
                    ReviewItemPlaceholder(
                        id=new_review_item_id(),
                        user_id=user_id,
                        node_id=node_id,
                        goal_id=goal_id,
                        status="ready",
                        enqueued=False,
                        created_at=utc_now(),
                    )
                )

            payload = {
                "user_id": user_id,
                "node_id": node_id,
                "goal_id": goal_id,
                "algorithm_version": stored.algorithm_version,
                "algorithm_state": stored.algorithm_state,
                "status": stored.status,
                "display_status": stored.display_status,
                "score": stored.score,
                "dimensions": dict(stored.dimensions),
                "version": stored.version,
                "mastered": stored.mastered,
                "skip_allowed": False,
                "evidence_ids": list(stored.evidence_ids),
                "layers_met": list(stored.layers_met),
                "layer_weights_eff": dict(stored.layer_weights_eff),
                "advisory": ADVISORY_PROVISIONAL,
            }
            assert_no_forbidden_copy(str(payload))

            pending = self._unit.outbox.append_pending(
                MasteryOutboxEvent(
                    id=new_outbox_id(),
                    event_type=EVENT_MASTERY_PROJECTION_UPDATED,
                    user_id=user_id,
                    node_id=node_id,
                    goal_id=goal_id,
                    payload=payload,
                    committed=False,
                    published=False,
                    created_at=utc_now(),
                )
            )
            committed = self._unit.outbox.commit(pending.id)
            published_event: MasteryOutboxEvent | None = None
            published_flag = False
            if publish:
                published_event = self._unit.outbox.publish_committed(committed.id)
                published_flag = True
            else:
                published_event = committed

            return MasteryProjectionResult(
                projection=stored,
                evidence_written=tuple(written),
                outbox_event=published_event,
                review_item=review,
                skipped_positive_update=skipped,
                error_code=error_code,
                published=published_flag,
            )

        return run_in_mastery_transaction(self._unit, _tx)

    def replay_projection(
        self,
        *,
        user_id: str,
        node_id: str,
        goal_id: str | None = None,
        algorithm_version: str = ALGORITHM_VERSION,
        persist: bool = True,
        publish: bool = False,
        layer_weights: dict[str, float] | None = None,
    ) -> NodeMasteryProjection:
        """Recompute projection from append-only evidence (deterministic)."""

        def _tx() -> NodeMasteryProjection:
            rows = [
                e
                for e in self._unit.evidence.list_for_node(user_id, node_id, goal_id)
                if e.algorithm_version == algorithm_version
            ]
            existing = self._unit.projections.get(user_id, node_id, goal_id)
            version = existing.version if existing is not None else 1
            projection = project_from_evidence(
                user_id=user_id,
                node_id=node_id,
                evidence_rows=rows,
                version=version,
                algorithm_version=algorithm_version,
                layer_weights=layer_weights,
            )
            projection = replace(projection, goal_id=goal_id, skip_allowed=False)
            if not persist:
                return projection
            stored = self._unit.projections.upsert(projection)
            if publish:
                pending = self._unit.outbox.append_pending(
                    MasteryOutboxEvent(
                        id=new_outbox_id(),
                        event_type=EVENT_MASTERY_PROJECTION_UPDATED,
                        user_id=user_id,
                        node_id=node_id,
                        goal_id=goal_id,
                        payload={
                            "user_id": user_id,
                            "node_id": node_id,
                            "goal_id": goal_id,
                            "algorithm_version": stored.algorithm_version,
                            "algorithm_state": stored.algorithm_state,
                            "status": stored.status,
                            "display_status": stored.display_status,
                            "score": stored.score,
                            "dimensions": dict(stored.dimensions),
                            "version": stored.version,
                            "mastered": stored.mastered,
                            "skip_allowed": False,
                            "replay": True,
                            "advisory": ADVISORY_PROVISIONAL,
                        },
                        created_at=utc_now(),
                    )
                )
                committed = self._unit.outbox.commit(pending.id)
                self._unit.outbox.publish_committed(committed.id)
            return stored

        return run_in_mastery_transaction(self._unit, _tx)

    def project_from_candidate_store(
        self,
        *,
        user_id: str,
        node_id: str,
        publish: bool = True,
    ) -> MasteryProjectionResult:
        """Convenience: pull provisional EvidenceCandidates for user×node and project."""
        cands = [
            c
            for c in self._candidates.list_for_user(user_id)
            if c.node_id == node_id
        ]
        return self.project_mastery_from_evidence(
            user_id=user_id,
            node_id=node_id,
            candidates=cands,
            publish=publish,
        )


_mastery_service = MasteryService()


def get_mastery_service() -> MasteryService:
    return _mastery_service


def reset_mastery_service_for_tests(
    service: MasteryService | None = None,
) -> MasteryService:
    global _mastery_service
    if service is not None:
        _mastery_service = service
    else:
        _mastery_service = MasteryService()
    return _mastery_service


__all__ = [
    "ALGORITHM_STATE",
    "MasteryProjectionResult",
    "MasteryService",
    "candidate_to_mastery_evidence",
    "get_mastery_service",
    "new_mastery_evidence_id",
    "project_fingerprint",
    "reset_mastery_service_for_tests",
]
