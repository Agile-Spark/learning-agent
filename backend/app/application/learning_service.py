"""MVP-5.9 learning facts, detail projection and completion gate.

The classroom journal is the source of learning facts.  This service only stores
derived self-check/feedback documents; all projections are recomputed from the
journal, making duplicate and out-of-order deliveries safe.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.db.durable import list_durable
from app.adapters.db.engine import get_session_factory
from app.adapters.db.models import DurableRecord, LearningGoal
from app.application.model_call import call_json_role
from app.contracts.model_outputs import (
    ContractRef,
    LearningFeedbackV1,
    SelfCheckGenerateV1,
)
from app.core.auth import Principal, ensure_owner
from app.core.classroom import get_thread_store
from app.core.errors import AppError
from app.core.goal_read_only import assert_goal_writes_enabled
from app.core.goals import GoalStore, get_goal_store, hash_request_body
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalPhase, GoalStatus
from app.domain.learning.projection import completion_gate, learning_progress

SELF_CHECK_KIND = "mvp59_self_check"
_lock = threading.RLock()
_documents: dict[str, dict[str, Any]] = {}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _syllabus(goal: GoalEntity) -> dict[str, Any] | None:
    doc = goal.plan_json or {}
    draft = doc.get("draft")
    if not isinstance(draft, dict):
        return None
    version = doc.get("plan_version") or draft.get("version")
    if not isinstance(version, int):
        return None
    syllabus = deepcopy(draft)
    syllabus["version"] = version
    syllabus["nodes"] = list(draft.get("nodes") or [])
    return syllabus


def _doc(goal_id: str) -> dict[str, Any]:
    for kind, doc_id, _owner, payload, _content in list_durable(SELF_CHECK_KIND):
        if kind == SELF_CHECK_KIND and doc_id == goal_id:
            return deepcopy(payload)
    return deepcopy(_documents.get(goal_id, {"self_check": None, "feedback": {}}))


@contextmanager
def _transaction(
    goal: GoalEntity, store: GoalStore
) -> Iterator[tuple[Any, dict[str, Any], Session | None]]:
    assert_goal_writes_enabled()
    factory = get_session_factory()
    if factory is None:
        with store._lock:
            current = store._goals.get(goal.id)
            _writable(current, goal)
            if current is None:
                raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
            working = deepcopy(current)
            payload = deepcopy(_documents.get(goal.id, {"self_check": None, "feedback": {}}))
            yield working, payload, None
            assert_goal_writes_enabled()
            store._goals[goal.id] = working
            _documents[goal.id] = payload
        return
    with factory.begin() as session:
        current_row = session.scalar(
            select(LearningGoal).where(LearningGoal.id == goal.id).with_for_update()
        )
        _writable(current_row, goal)
        row = session.get(DurableRecord, (SELF_CHECK_KIND, goal.id))
        payload = deepcopy(row.payload) if row else {"self_check": None, "feedback": {}}
        yield current_row, payload, session
        assert_goal_writes_enabled()
        if row is None:
            session.add(
                DurableRecord(
                    kind=SELF_CHECK_KIND,
                    doc_id=goal.id,
                    owner_user_id=goal.owner_user_id,
                    payload=payload,
                )
            )
        else:
            row.payload = payload
            row.updated_at = datetime.now(UTC)


def _writable(current: Any, previous: GoalEntity) -> None:
    assert_goal_writes_enabled()
    if current is None or current.owner_user_id != previous.owner_user_id:
        raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
    if current.lifecycle_status != "active" or str(current.goal_phase) not in {
        "confirmed",
        "studying",
    }:
        raise AppError(code="STATE_TRANSITION_DENIED", message="Goal is read-only", status_code=422)
    if current.fencing_version != previous.fencing_version:
        raise AppError(code="STALE_FENCING", message="Goal write lease is stale", status_code=409)
    if current.confirmed_version != previous.confirmed_version:
        raise AppError(
            code="VERSION_CONFLICT", message="Confirmed version changed", status_code=409
        )
    if getattr(current, "migration_status", "ready") != "ready":
        raise AppError(
            code="MIGRATION_RECONCILIATION_REQUIRED",
            message="Goal requires reconciliation",
            status_code=409,
        )


def _journal_records(goal: GoalEntity, session: Session | None = None) -> list[dict[str, Any]]:
    """Normalize classroom events and de-duplicate by event id."""
    if not goal.classroom_thread_id:
        return []
    factory = get_session_factory()
    if session is None and factory is not None:
        with factory() as read_session:
            return _journal_records(goal, read_session)
    events: list[Any] = []
    if session is not None:
        from app.adapters.db.models import ClassroomThreadRow, LearningEventRow
        from app.modules.classroom.adapters.orm import ClassroomEventJournalRow

        thread = session.get(ClassroomThreadRow, goal.classroom_thread_id)
        if thread is None or thread.owner_user_id != goal.owner_user_id:
            return []
        events.extend(
            session.scalars(
                select(ClassroomEventJournalRow)
                .where(ClassroomEventJournalRow.thread_id == goal.classroom_thread_id)
                .order_by(ClassroomEventJournalRow.seq.asc())
            )
        )
        events.extend(
            session.scalars(
                select(LearningEventRow)
                .where(LearningEventRow.thread_id == goal.classroom_thread_id)
                .order_by(LearningEventRow.seq.asc())
            )
        )
    try:
        from app.modules.classroom.public import get_classroom_v2_facade

        if session is None:
            facade = get_classroom_v2_facade()
            after_seq = 0
            while True:
                page = facade.list_journal_page(
                    owner_user_id=goal.owner_user_id,
                    thread_id=goal.classroom_thread_id,
                    after_seq=after_seq,
                    limit=500,
                )
                events.extend(page.events)
                if not page.events or len(page.events) < 500:
                    break
                next_seq = max(event.seq for event in page.events)
                if next_seq <= after_seq:
                    break
                after_seq = next_seq
    except Exception:
        # Legacy classroom store remains a supported read path during migration.
        events.extend(get_thread_store().list_events(goal.classroom_thread_id, limit=10000))

    seen: set[str] = set()
    records: list[dict[str, Any]] = []
    syllabus = _syllabus(goal) or {}
    nodes = {
        str(node.get("node_id")): node
        for node in syllabus.get("nodes", [])
        if isinstance(node, dict)
    }
    for event in events:
        event_id = str(getattr(event, "event_id", None) or getattr(event, "id", ""))
        if not event_id or event_id in seen:
            continue
        seen.add(event_id)
        event_type = str(getattr(event, "event_type", None) or getattr(event, "type", ""))
        payload = dict(getattr(event, "payload", None) or getattr(event, "data", {}) or {})
        node_id = payload.get("node_id") or payload.get("current_node_id")
        if node_id is not None:
            node_id = str(node_id)
        completed = (
            payload.get("node_completed") is True or payload.get("original_task_completed") is True
        )
        # Terminal classroom events are evidence only when tied to a known node.
        if node_id not in nodes:
            node_id = None
            completed = False
        occurred = getattr(event, "created_at", None)
        if isinstance(occurred, datetime):
            occurred_value = occurred.isoformat()
        else:
            occurred_value = str(payload.get("occurred_at") or "1970-01-01T00:00:00+00:00")
        evidence = payload.get("evidence_refs") or payload.get("context_refs") or []
        if not isinstance(evidence, list):
            evidence = [str(evidence)]
        records.append(
            {
                "record_id": event_id,
                "event_id": event_id,
                "event_type": event_type,
                "syllabus_version": payload.get("syllabus_version"),
                "node_id": node_id,
                "node_completed": completed,
                "occurred_at": occurred_value,
                "summary": str(payload.get("summary") or payload.get("text") or event_type),
                "evidence_refs": [str(ref) for ref in evidence if ref],
                "next_step": str(payload.get("next_step") or "继续练习并提交可验证结果"),
            }
        )
    records.sort(key=lambda row: (row["occurred_at"], row["record_id"]), reverse=True)
    return records


def _project_evidence(goal: GoalEntity, session: Session | None = None) -> dict[str, Any]:
    # ProjectService is intentionally read through its public contract.
    if session is not None:
        rows = session.scalars(
            select(DurableRecord).where(
                DurableRecord.kind.in_(["project", "project_stage"]),
                DurableRecord.owner_user_id == goal.owner_user_id,
            )
        ).all()
        project = next(
            (
                row.payload
                for row in rows
                if row.kind == "project" and row.payload.get("goal_id") == goal.id
            ),
            None,
        )
        stages = [
            row.payload
            for row in rows
            if row.kind == "project_stage" and row.payload.get("goal_id") == goal.id
        ]
        if not project:
            return {"passed": False, "status": "not_started", "evidence_refs": []}
        return {
            "passed": project.get("status") == "completed"
            and project.get("course_version_id") == goal.course_version_id,
            "status": project.get("status"),
            "evidence_refs": [stage["id"] for stage in stages if stage.get("status") == "passed"],
        }
    try:
        from app.application.project_service import ProjectService

        store = ProjectService()._projects  # read-only store access
        project_record = store.get_project_by_goal(goal.id)
        if project_record is None:
            return {"passed": False, "status": "not_started", "evidence_refs": []}
        stage_records = store.list_stages_for_goal(goal.id)
        passed = project_record.status == "completed"
        refs = [stage.id for stage in stage_records if stage.status == "passed"]
        return {"passed": passed, "status": project_record.status, "evidence_refs": refs}
    except Exception:
        return {"passed": False, "status": "not_started", "evidence_refs": []}


class LearningService:
    def __init__(self, goal_store: GoalStore | None = None) -> None:
        self._goal_store = goal_store

    @property
    def goals(self) -> GoalStore:
        return self._goal_store or get_goal_store()

    def _goal(self, principal: Principal, goal_id: str) -> GoalEntity:
        goal = self.goals.get(goal_id)
        if goal is None:
            raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
        ensure_owner(goal.owner_user_id, principal)
        return goal

    def _self_check(self, goal: GoalEntity) -> dict[str, Any]:
        data = _doc(goal.id).get("self_check")
        if not isinstance(data, dict):
            return {"version": None, "status": "not_generated", "items": [], "all_submitted": False}
        items = list(data.get("items") or [])
        return {
            "version": data.get("version"),
            "status": data.get("status", "not_generated"),
            "items": items,
            "all_submitted": bool(items) and all(item.get("submitted") is True for item in items),
        }

    def generate_self_check(
        self, principal: Principal, goal_id: str, *, idempotency_key: str
    ) -> dict[str, Any]:
        goal = self._goal(principal, goal_id)
        if goal.goal_phase in {GoalPhase.completed, GoalPhase.archived}:
            existing = _doc(goal.id).get("self_check")
            if isinstance(existing, dict) and existing.get("status") == "ready":
                return deepcopy(existing)
            raise AppError(
                code="STATE_TRANSITION_DENIED", message="Goal is read-only", status_code=422
            )
        _writable(goal, goal)
        if goal.lifecycle_status != "active" or goal.goal_phase == GoalPhase.deleted:
            raise AppError(
                code="STATE_TRANSITION_DENIED", message="Goal is read-only", status_code=422
            )
        with _lock:
            existing = _doc(goal.id).get("self_check")
            if isinstance(existing, dict) and existing.get("status") == "ready":
                return deepcopy(existing)
            syllabus = _syllabus(goal)
            if (
                syllabus is None
                or not syllabus.get("nodes")
                or syllabus["version"] != goal.confirmed_version
            ):
                raise AppError(
                    code="PLAN_INCOMPLETE",
                    message="Confirmed syllabus is required",
                    status_code=422,
                )
            try:
                candidate = call_json_role(
                    role="self_check_generate",
                    context={
                        "trusted": {
                            "nodes": syllabus["nodes"],
                            "completion_project": (goal.plan_json or {})
                            .get("draft", {})
                            .get("completion_project"),
                            "project": _project_evidence(goal),
                        }
                    },
                    parse=SelfCheckGenerateV1.model_validate,
                    contract_ref=ContractRef(id="SelfCheckGenerate", version="1"),
                    timeout_ms=60000,
                    max_output_tokens=2048,
                )
            except AppError as exc:
                with _transaction(goal, self.goals) as (_, document, _session):
                    document["self_check"] = {
                        "status": "failed",
                        "version": None,
                        "items": [],
                        "error_code": exc.code,
                    }
                raise
            texts = [str(text).strip() for text in candidate.items]
            invalid = (
                not texts
                or len(texts) > 10
                or len(set(texts)) != len(texts)
                or any(not text or len(text) > 500 for text in texts)
            )
            if invalid:
                raise AppError(
                    code="MODEL_OUTPUT_INVALID",
                    message="Invalid self-check items",
                    status_code=502,
                )
            project = _project_evidence(goal)
            payload = {
                "version": 1,
                "status": "ready",
                "source_syllabus_version": syllabus["version"],
                "source_project": project,
                "items": [
                    {"id": f"check_{i + 1}", "text": text, "checked": False, "submitted": False}
                    for i, text in enumerate(texts)
                ],
                "generated_at": _now(),
                "idempotency_key": idempotency_key,
            }
            with _transaction(goal, self.goals) as (_current, document, _session):
                document["self_check"] = payload
            return deepcopy(payload)

    def update_self_check(
        self,
        principal: Principal,
        goal_id: str,
        *,
        expected_version: int,
        checked_item_ids: list[str],
        submit: bool,
        idempotency_key: str = "",
    ) -> dict[str, Any]:
        goal = self._goal(principal, goal_id)
        request_hash = hash_request_body(
            {
                "version": expected_version,
                "checked_item_ids": sorted(checked_item_ids),
                "submit": submit,
            }
        )
        replay = _doc(goal.id).get("requests", {}).get(idempotency_key) if idempotency_key else None
        if replay is not None:
            if replay["hash"] != request_hash:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Key reused with different selection",
                    status_code=409,
                )
            return deepcopy(replay["response"])
        with _transaction(goal, self.goals) as (_current, document, _session):
            request_hash = hash_request_body(
                {
                    "version": expected_version,
                    "checked_item_ids": sorted(checked_item_ids),
                    "submit": submit,
                }
            )
            requests = document.setdefault("requests", {})
            replay = requests.get(idempotency_key) if idempotency_key else None
            if replay is not None:
                if replay["hash"] != request_hash:
                    raise AppError(
                        code="IDEMPOTENCY_CONFLICT",
                        message="Key reused with different selection",
                        status_code=409,
                    )
                return deepcopy(replay["response"])
            check = document.get("self_check")
            if not isinstance(check, dict) or check.get("status") != "ready":
                raise AppError(
                    code="PLAN_INCOMPLETE", message="Generate self-check first", status_code=422
                )
            if check.get("version") != expected_version:
                raise AppError(
                    code="VERSION_CONFLICT", message="Self-check version mismatch", status_code=409
                )
            valid_ids = {item["id"] for item in check["items"]}
            if any(item_id not in valid_ids for item_id in checked_item_ids):
                raise AppError(
                    code="VALIDATION_ERROR", message="Unknown self-check item", status_code=400
                )
            selected = set(checked_item_ids)
            for item in check["items"]:
                item["checked"] = item["id"] in selected
                item["submitted"] = bool(submit and item["checked"])
            if submit and not all(item["submitted"] for item in check["items"]):
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="All self-check items must be checked",
                    status_code=400,
                )
            result = deepcopy(check)
            result["all_submitted"] = bool(submit)
            if idempotency_key:
                requests[idempotency_key] = {"hash": request_hash, "response": result}
            progress = learning_progress(_syllabus(goal), _journal_records(goal, _session))
            project = _project_evidence(goal, _session)
            if (
                completion_gate(progress, project, check)["eligible"]
                and str(_current.goal_phase) == "studying"
            ):
                if _session is not None:
                    _current.goal_phase = GoalPhase.completed.value
                    _current.status = GoalStatus.completed.value
                    _current.updated_at = datetime.now(UTC)
                    _current.parsed_fields = {
                        **dict(_current.parsed_fields or {}),
                        "completion_gate_verified": True,
                    }
                elif isinstance(_current, GoalEntity):
                    _current.goal_phase = GoalPhase.completed
                    _current.status = GoalStatus.completed
                    _current.updated_at = datetime.now(UTC)
                    _current.parsed_fields = {
                        **dict(_current.parsed_fields or {}),
                        "completion_gate_verified": True,
                    }
        return result

    def detail(
        self,
        principal: Principal,
        goal_id: str,
        *,
        limit: int = 20,
        before_record_id: str | None = None,
    ) -> dict[str, Any]:
        goal = self._goal(principal, goal_id)
        syllabus = _syllabus(goal)
        records = _journal_records(goal)
        progress = learning_progress(syllabus, records)
        project = _project_evidence(goal)
        check = self._self_check(goal)
        gate = completion_gate(progress, project, check)
        if before_record_id:
            indexes = {item["record_id"]: i for i, item in enumerate(records)}
            start = indexes.get(before_record_id)
            if start is not None:
                records = records[start + 1 :]
        page = records[: max(1, min(limit, 100))]
        next_cursor = page[-1]["record_id"] if len(records) > len(page) else None
        readonly = (
            "已完成目标只读"
            if goal.goal_phase in {GoalPhase.completed, GoalPhase.archived, GoalPhase.deleted}
            else None
        )
        return {
            "goal": {
                "id": goal.id,
                "status": goal.status.value,
                "goal_phase": goal.goal_phase.value,
                "course_version_id": goal.course_version_id,
            },
            "syllabus": syllabus,
            "confirmation_summary": "已确认学习大纲" if syllabus else None,
            "generation_status": "locked" if syllabus else "unavailable",
            "progress": progress,
            "project": project,
            "self_check": check,
            "learning_records": {
                "items": [self._with_feedback(goal, item) for item in page],
                "next_cursor": next_cursor,
            },
            "next_step": (
                "已满足完成条件" if gate["eligible"] else "继续完成学习节点、项目成果与自检清单"
            ),
            "readonly_reason": readonly,
            "completion_gate": gate,
            "legacy_completion_unverified": bool(
                (goal.parsed_fields or {}).get("legacy_completion_unverified")
            ),
        }

    def feedback(self, principal: Principal, goal_id: str, event_id: str) -> dict[str, Any]:
        goal = self._goal(principal, goal_id)
        _writable(goal, goal)
        records = _journal_records(goal)
        record = next((item for item in records if item["event_id"] == event_id), None)
        if record is None:
            raise AppError(code="NOT_FOUND", message="Learning record not found", status_code=404)
        existing = _doc(goal.id).get("feedback", {}).get(event_id)
        if existing and existing.get("status") == "ready":
            return deepcopy(existing)
        try:
            candidate = call_json_role(
                role="learning_feedback",
                context={"trusted": record},
                parse=LearningFeedbackV1.model_validate,
                contract_ref=ContractRef(id="LearningFeedback", version="1"),
                timeout_ms=30000,
                max_output_tokens=1024,
            )
        except AppError as exc:
            with _transaction(goal, self.goals) as (_, document, _session):
                document.setdefault("feedback", {})[event_id] = {
                    "event_id": event_id,
                    "status": "failed",
                    "error_code": exc.code,
                }
            raise
        if (
            any(token in candidate.summary.lower() for token in ("已掌握", "已完成", "mastered"))
            and not record["node_completed"]
        ):
            raise AppError(
                code="MODEL_OUTPUT_INVALID",
                message="Feedback contains unsupported completion claim",
                status_code=502,
            )
        with _lock:
            feedback = {
                "event_id": event_id,
                "syllabus_version": record.get("syllabus_version"),
                "node_id": record.get("node_id"),
                "summary": candidate.summary,
                "evidence_refs": list(record["evidence_refs"]),
                "next_step": candidate.next_step,
                "status": "ready",
            }
            with _transaction(goal, self.goals) as (_current, document, _session):
                document.setdefault("feedback", {})[event_id] = feedback
            return deepcopy(feedback)

    def _with_feedback(self, goal: GoalEntity, record: dict[str, Any]) -> dict[str, Any]:
        copy = dict(record)
        copy["feedback"] = deepcopy(_doc(goal.id).get("feedback", {}).get(record["event_id"]))
        return copy

    def goal_progress_percent(self, goal: GoalEntity) -> int:
        records = _journal_records(goal)
        return learning_progress(_syllabus(goal), records)["percent"]


_service = LearningService()


def get_learning_service() -> LearningService:
    return _service


def goal_progress_percent(goal: GoalEntity) -> int:
    """Shared list/detail progress projection. Reads facts only."""
    return _service.goal_progress_percent(goal)
