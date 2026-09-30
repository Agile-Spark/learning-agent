"""Goal learning service regression for the three-fact completion gate."""

from __future__ import annotations

import os
import uuid
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.adapters.db.base import Base
from app.adapters.db.engine import reset_engine_for_tests
from app.adapters.db.models import ClassroomThreadRow, DurableRecord, LearningEventRow, LearningGoal
from app.adapters.db.pg_project import SqlAlchemyProjectStore
from app.adapters.db.pg_stores import SqlAlchemyGoalStore
from app.api.v2.learning import router
from app.application import learning_service as module
from app.application.learning_service import LearningService
from app.contracts.model_outputs import LearningFeedbackV1, SelfCheckGenerateV1
from app.core.auth import Principal, require_user
from app.core.errors import AppError, register_exception_handlers
from app.core.goals import GoalStore, init_goal_store, reset_goal_store_for_tests
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalPhase, GoalStatus
from app.domain.project.models import GoalProjectRecord, ProjectStageRecord

OWNER = Principal("owner", "session")


@pytest.fixture()
def service(monkeypatch: pytest.MonkeyPatch) -> LearningService:
    reset_engine_for_tests()
    module._documents.clear()
    store = GoalStore()
    store._goals["goal"] = GoalEntity(
        id="goal",
        owner_user_id="owner",
        raw_text="Learn Python",
        status=GoalStatus.active,
        goal_phase=GoalPhase.studying,
        confirmed_version=2,
        course_version_id="personal:goal:2",
        plan_json={
            "plan_version": 2,
            "draft": {"version": 2, "nodes": [{"node_id": "a", "title": "A"}]},
        },
    )
    module._documents["goal"] = {
        "self_check": {
            "version": 1,
            "status": "ready",
            "items": [{"id": "c", "text": "Explain A", "checked": False, "submitted": False}],
        },
        "feedback": {},
    }
    monkeypatch.setattr(module, "_journal_records", lambda *_args: [])
    monkeypatch.setattr(
        module,
        "_project_evidence",
        lambda *_args: {"passed": False, "evidence_refs": [], "status": "not_started"},
    )
    return LearningService(store)


def completed_record() -> dict[str, Any]:
    return {
        "record_id": "event",
        "event_id": "event",
        "node_id": "a",
        "syllabus_version": 2,
        "node_completed": True,
        "evidence_refs": ["proof"],
        "summary": "Result",
        "next_step": "Practice",
        "occurred_at": "2026-01-01T00:00:00+00:00",
    }


def test_detail_and_api_are_read_only_and_cross_owner_is_404(service: LearningService) -> None:
    before = deepcopy(service.goals._goals["goal"])
    documents = deepcopy(module._documents)
    detail = service.detail(OWNER, "goal")
    assert detail["progress"]["percent"] == 0
    assert service.goals._goals["goal"] == before
    assert module._documents == documents
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(router, prefix="/api/v2")
    app.dependency_overrides[module.get_learning_service] = lambda: service
    app.dependency_overrides[require_user] = lambda: Principal("other", "session")
    with TestClient(app) as client:
        assert client.get("/api/v2/goals/goal/detail").status_code == 404


@pytest.mark.parametrize("missing", ["nodes", "project", "check"])
def test_missing_gate_does_not_complete(
    service: LearningService, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.setattr(
        module,
        "_journal_records",
        lambda *_args: [] if missing == "nodes" else [completed_record()],
    )
    monkeypatch.setattr(
        module,
        "_project_evidence",
        lambda *_args: {"passed": missing != "project", "evidence_refs": ["project"]},
    )
    service.update_self_check(
        OWNER,
        "goal",
        expected_version=1,
        checked_item_ids=["c"],
        submit=missing != "check",
        idempotency_key="key",
    )
    current = service.goals.get("goal")
    assert current is not None and current.goal_phase == GoalPhase.studying


def test_complete_only_studying_and_idempotent_retry_after_completion(
    service: LearningService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_journal_records", lambda *_args: [completed_record()])
    monkeypatch.setattr(
        module, "_project_evidence", lambda *_args: {"passed": True, "evidence_refs": ["project"]}
    )
    first = service.update_self_check(
        OWNER,
        "goal",
        expected_version=1,
        checked_item_ids=["c"],
        submit=True,
        idempotency_key="key",
    )
    current = service.goals.get("goal")
    assert current is not None and current.goal_phase == GoalPhase.completed
    assert (
        service.update_self_check(
            OWNER,
            "goal",
            expected_version=1,
            checked_item_ids=["c"],
            submit=True,
            idempotency_key="key",
        )
        == first
    )
    with pytest.raises(AppError, match="Key reused") as raised:
        service.update_self_check(
            OWNER,
            "goal",
            expected_version=1,
            checked_item_ids=[],
            submit=False,
            idempotency_key="key",
        )
    assert raised.value.status_code == 409


def test_confirmed_goal_cannot_complete(
    service: LearningService, monkeypatch: pytest.MonkeyPatch
) -> None:
    service.goals._goals["goal"].goal_phase = GoalPhase.confirmed
    monkeypatch.setattr(module, "_journal_records", lambda *_args: [completed_record()])
    monkeypatch.setattr(
        module, "_project_evidence", lambda *_args: {"passed": True, "evidence_refs": ["project"]}
    )
    service.update_self_check(
        OWNER, "goal", expected_version=1, checked_item_ids=["c"], submit=True
    )
    current = service.goals.get("goal")
    assert current is not None and current.goal_phase == GoalPhase.confirmed


def test_self_check_failure_persists_and_can_retry(
    service: LearningService, monkeypatch: pytest.MonkeyPatch
) -> None:
    module._documents["goal"]["self_check"] = None

    def failed(**_kwargs: Any) -> Any:
        raise AppError(code="UPSTREAM_TIMEOUT", message="timeout", status_code=502)

    monkeypatch.setattr(module, "call_json_role", failed)
    with pytest.raises(AppError):
        service.generate_self_check(OWNER, "goal", idempotency_key="key")
    assert service.detail(OWNER, "goal")["self_check"]["status"] == "failed"
    monkeypatch.setattr(
        module, "call_json_role", lambda **_kwargs: SelfCheckGenerateV1(items=["Explain A"])
    )
    assert service.generate_self_check(OWNER, "goal", idempotency_key="retry")["status"] == "ready"


def test_feedback_failure_persists_and_can_retry(
    service: LearningService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_journal_records", lambda *_args: [completed_record()])

    def failed(**_kwargs: Any) -> Any:
        raise AppError(code="UPSTREAM_TIMEOUT", message="timeout", status_code=502)

    monkeypatch.setattr(module, "call_json_role", failed)
    with pytest.raises(AppError):
        service.feedback(OWNER, "goal", "event")
    assert module._documents["goal"]["feedback"]["event"]["status"] == "failed"
    monkeypatch.setattr(
        module,
        "call_json_role",
        lambda **_kwargs: LearningFeedbackV1(summary="Result recorded", next_step="Practice"),
    )
    assert service.feedback(OWNER, "goal", "event")["status"] == "ready"


def test_commit_guard_rolls_back_goal_and_document(
    service: LearningService, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = deepcopy(service.goals._goals["goal"])
    documents = deepcopy(module._documents)
    calls = 0

    def guard() -> None:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise AppError(code="GOAL_READ_ONLY", message="disabled", status_code=503)

    monkeypatch.setattr(module, "assert_goal_writes_enabled", guard)
    monkeypatch.setattr(module, "_journal_records", lambda *_args: [completed_record()])
    monkeypatch.setattr(
        module, "_project_evidence", lambda *_args: {"passed": True, "evidence_refs": ["project"]}
    )
    with pytest.raises(AppError):
        service.update_self_check(
            OWNER, "goal", expected_version=1, checked_item_ids=["c"], submit=True
        )
    assert service.goals._goals["goal"] == before
    assert module._documents == documents


@pytest.mark.skipif(
    not os.environ.get("LA_TEST_DATABASE_URL"), reason="LA_TEST_DATABASE_URL is required"
)
def test_real_pg_three_fact_gate_is_atomic() -> None:
    """Exercise journal/project/self-check facts against one PostgreSQL Goal lock."""
    from app.adapters.db.engine import get_engine, init_engine

    url = os.environ["LA_TEST_DATABASE_URL"]
    reset_engine_for_tests()
    init_engine(url)
    engine = get_engine()
    assert engine is not None
    Base.metadata.create_all(engine)
    goal_id = f"mvp59_learning_{uuid.uuid4().hex}"
    now = datetime.now(UTC)
    draft = {"version": 2, "nodes": [{"node_id": "a", "title": "A"}]}
    with Session(engine) as session:
        session.add(
            ClassroomThreadRow(
                id=f"thread_{goal_id}",
                goal_id=goal_id,
                owner_user_id="pg_learning_owner",
                course_version_id=f"personal:{goal_id}:2",
                phase="teaching",
                current_node_id="a",
            )
        )
        session.add(
            LearningGoal(
                id=goal_id,
                owner_user_id="pg_learning_owner",
                raw_text="Learn Python",
                status="active",
                goal_phase="studying",
                migration_status="ready",
                confirmed_version=2,
                course_version_id=f"personal:{goal_id}:2",
                plan_json={"plan_version": 2, "draft": draft},
                parsed_fields={},
            )
        )
        session.flush()
        session.add(
            # Evidence is deliberately complete only after a project row is added.
            LearningEventRow(
                id=f"event_{goal_id}",
                thread_id=f"thread_{goal_id}",
                seq=1,
                event_type="node.completed",
                payload={
                    "node_id": "a",
                    "syllabus_version": 2,
                    "node_completed": True,
                    "evidence_refs": ["proof"],
                },
            )
        )
        session.commit()
    store = SqlAlchemyGoalStore()
    goal = store.get(goal_id)
    assert goal is not None
    init_goal_store(database_url=url)
    service = LearningService()
    self_check = {
        "self_check": {
            "version": 1,
            "status": "ready",
            "items": [{"id": "c", "text": "Explain A", "checked": False, "submitted": False}],
        },
        "feedback": {},
    }
    with Session(engine) as session:
        session.add(
            DurableRecord(
                kind="mvp59_self_check",
                doc_id=goal_id,
                owner_user_id="pg_learning_owner",
                payload=self_check,
            )
        )
        session.commit()
    # The real journal uses a thread binding, so bind the Goal to the inserted thread.
    with Session(engine) as session:
        row = session.get(LearningGoal, goal_id)
        assert row is not None
        row.classroom_thread_id = f"thread_{goal_id}"
        session.commit()
    goal = store.get(goal_id)
    assert goal is not None
    project = GoalProjectRecord(
        id=f"project_{goal_id}",
        goal_id=goal_id,
        owner_user_id="pg_learning_owner",
        course_version_id=goal.course_version_id or "",
        theme="personal",
        title="Project",
        completion_project="Deliver",
        status="completed",
        stage_ids=("stage",),
        created_at=now,
        updated_at=now,
        completed_at=now,
    )
    project_store = SqlAlchemyProjectStore()
    project_store.run_transaction(goal, lambda: project_store.put_project(project))
    project_store.run_transaction(
        goal,
        lambda: project_store.put_stage(
            ProjectStageRecord(
                id=f"stage_{goal_id}",
                goal_id=goal_id,
                owner_user_id="pg_learning_owner",
                stage_code="deliver",
                order=1,
                title="Deliver",
                rubric_ref="rubric",
                description="Deliver",
                status="passed",
                required_checklist=(),
                min_artifact_refs=1,
                min_summary_chars=0,
                artifact_refs=("artifact",),
            )
        ),
    )
    principal = Principal("pg_learning_owner", "session")
    result = service.update_self_check(
        principal,
        goal_id,
        expected_version=1,
        checked_item_ids=["c"],
        submit=True,
        idempotency_key="pg-submit",
    )
    assert result["all_submitted"] is True
    with Session(engine) as session:
        updated = session.get(LearningGoal, goal_id)
        assert updated is not None and updated.goal_phase == "completed"
    reset_engine_for_tests()
    reset_goal_store_for_tests()
