"""Project facts commit atomically behind the Goal lifecycle fence."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.base import Base
from app.adapters.db.engine import (
    get_engine,
    get_session_factory,
    init_engine,
    reset_engine_for_tests,
)
from app.adapters.db.models import DurableRecord, LearningGoal
from app.adapters.db.pg_project import SqlAlchemyProjectStore
from app.adapters.db.pg_stores import SqlAlchemyGoalStore
from app.core.errors import AppError
from app.core.project import ProjectIdempotencyRecord
from app.domain.project.models import GoalProjectRecord, ProjectOutboxEvent


@pytest.fixture()
def db(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    reset_engine_for_tests()
    init_engine(f"sqlite:///{tmp_path / 'project.sqlite'}")
    engine = get_engine()
    factory = get_session_factory()
    assert engine is not None and factory is not None
    Base.metadata.create_all(engine)
    with factory.begin() as session:
        session.add(
            LearningGoal(
                id="goal",
                owner_user_id="owner",
                raw_text="Python",
                status="active",
                goal_phase="studying",
                migration_status="ready",
                parsed_fields={},
            )
        )
    yield factory
    reset_engine_for_tests()


def _project() -> GoalProjectRecord:
    now = datetime.now(UTC)
    return GoalProjectRecord(
        id="proj_goal",
        goal_id="goal",
        owner_user_id="owner",
        course_version_id="personal:goal:1",
        theme="personal",
        title="Project",
        completion_project="Deliver",
        status="completed",
        stage_ids=(),
        created_at=now,
        updated_at=now,
        completed_at=now,
    )


def test_atomic_rollback_and_restart_read(db: sessionmaker[Session]) -> None:
    store = SqlAlchemyProjectStore()
    goal = SqlAlchemyGoalStore().get("goal")
    assert goal is not None
    project = _project()

    def fail() -> None:
        store.put_project(project)
        store.append_outbox_pending(
            ProjectOutboxEvent(
                id="event",
                event_type="project_stage.completed",
                payload={"goal_id": "goal", "owner_user_id": "owner"},
            )
        )
        raise RuntimeError("injected crash")

    with pytest.raises(RuntimeError):
        store.run_transaction(goal, fail)
    with db() as session:
        assert session.scalars(select(DurableRecord)).all() == []

    def commit() -> None:
        store.put_project(project)
        store.put_idempotency(
            ProjectIdempotencyRecord(
                owner_user_id="owner",
                key="submit",
                request_hash="hash",
                route="submit",
                goal_id="goal",
                stage_id="stage",
                response_status=200,
                response_body={"passed": True},
            )
        )
        store.append_outbox_pending(
            ProjectOutboxEvent(
                id="event",
                event_type="project_stage.completed",
                payload={"goal_id": "goal", "owner_user_id": "owner"},
            )
        )
        store.commit_outbox("event")
        store.publish_outbox("event")

    store.run_transaction(goal, commit)
    restarted = SqlAlchemyProjectStore()
    assert restarted.get_project_by_goal("goal") == project
    replay = restarted.get_idempotency("owner", "submit")
    assert replay is not None
    assert replay.response_body == {"passed": True}
    assert restarted.list_published_outbox()[0].id == "event"


@pytest.mark.parametrize(
    "phase,lifecycle,expected",
    [
        ("archived", "active", "STATE_TRANSITION_DENIED"),
        ("deleted", "soft_deleted", "STATE_TRANSITION_DENIED"),
        ("studying", "deleting", "GOAL_DELETING"),
        ("studying", "delete_failed", "GOAL_DELETE_FAILED"),
    ],
)
def test_late_result_rejected_and_existing_facts_retained(
    db: sessionmaker[Session], phase: str, lifecycle: str, expected: str
) -> None:
    store = SqlAlchemyProjectStore()
    goal = SqlAlchemyGoalStore().get("goal")
    assert goal is not None
    project = _project()
    store.run_transaction(goal, lambda: store.put_project(project))
    with db.begin() as session:
        row = session.get(LearningGoal, "goal")
        assert row is not None
        row.goal_phase, row.lifecycle_status = phase, lifecycle
        row.fencing_version += 1
    with pytest.raises(AppError) as rejected:
        store.run_transaction(
            goal, lambda: store.put_project(replace(project, status="in_progress"))
        )
    assert rejected.value.code == expected
    assert store.get_project_by_goal("goal") == project


def test_stale_token_and_wrong_owner_rejected(db: sessionmaker[Session]) -> None:
    store = SqlAlchemyProjectStore()
    goal = SqlAlchemyGoalStore().get("goal")
    assert goal is not None
    with pytest.raises(AppError) as owner:
        store.run_transaction(
            replace(goal, owner_user_id="other"), lambda: store.put_project(_project())
        )
    assert owner.value.code == "NOT_FOUND"
    with pytest.raises(AppError) as stale:
        store.run_transaction(
            replace(goal, fencing_version=99), lambda: store.put_project(_project())
        )
    assert stale.value.code == "STALE_FENCING"
