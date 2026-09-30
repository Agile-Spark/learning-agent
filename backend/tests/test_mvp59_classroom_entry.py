"""Goal and classroom entry share one durable transaction."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.base import Base
from app.adapters.db.engine import (
    get_engine,
    get_session_factory,
    init_engine,
    reset_engine_for_tests,
)
from app.adapters.db.models import (
    AgentRunRow,
    ClassroomThreadRow,
    GoalSyllabusNodeRow,
    GoalSyllabusVersionRow,
    IdempotencyRecordRow,
    LearningGoal,
)
from app.adapters.db.pg_stores import SqlAlchemyGoalStore
from app.core.errors import AppError


@pytest.fixture()
def confirmed_goal(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    reset_engine_for_tests()
    init_engine(f"sqlite:///{tmp_path / 'classroom-entry.sqlite'}")
    engine = get_engine()
    factory = get_session_factory()
    assert engine is not None and factory is not None
    Base.metadata.create_all(engine)
    draft = {
        "schema_version": "SyllabusDraftV1",
        "goal": "Learn Python",
        "title": "Python basics",
        "version": 1,
        "nodes": [
            {
                "node_id": "intro",
                "order": 1,
                "title": "Variables",
                "description": "Learn variables",
                "suggested_learning_time": 30,
                "difficulty": "easy",
                "knowledge_points": [
                    {"name": "Names", "description": "Name values"},
                    {"name": "Types", "description": "Recognize types"},
                    {"name": "Assignment", "description": "Assign values"},
                ],
                "lesson_script": (
                    "Introduce variables and value types, then assign values in short "
                    "examples. Change each assignment and explain the resulting output."
                ),
            }
        ],
        "completion_project": (
            "Create a Python program using variables, submit its output, "
            "and explain how assignments change the result."
        ),
    }
    with factory.begin() as session:
        session.add(
            LearningGoal(
                id="goal_classroom",
                owner_user_id="owner",
                raw_text="Learn Python",
                status="active",
                goal_phase="confirmed",
                migration_status="ready",
                course_version_id="personal:goal_classroom:1",
                confirmed_version=1,
                current_draft_version=1,
                plan_json={
                    "phase": "locked",
                    "locked": True,
                    "plan_version": 1,
                    "current_node_id": "intro",
                    "draft": draft,
                },
                parsed_fields={},
            )
        )
        session.add(
            GoalSyllabusVersionRow(
                goal_id="goal_classroom",
                version=1,
                owner_user_id="owner",
                payload=draft,
            )
        )
        session.add(
            GoalSyllabusNodeRow(
                goal_id="goal_classroom",
                version=1,
                node_id="intro",
                owner_user_id="owner",
                node_order=1,
            )
        )
    yield factory
    reset_engine_for_tests()


def test_entry_is_idempotent_and_binds_studying_goal(
    confirmed_goal: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalStore()
    stale_goal = store.get("goal_classroom")
    assert stale_goal is not None
    first = store.enter_classroom("goal_classroom", "owner", "enter-1")
    replay = store.enter_classroom("goal_classroom", "owner", "enter-1")
    second_key = store.enter_classroom("goal_classroom", "owner", "enter-2")
    assert first == replay
    assert first["goal_phase"] == "studying"
    assert second_key["thread_id"] == first["thread_id"]
    store.put(stale_goal)
    with confirmed_goal() as session:
        goal = session.get(LearningGoal, "goal_classroom")
        assert goal is not None
        assert goal.goal_phase == "studying"
        assert goal.classroom_thread_id == first["thread_id"]
        assert goal.classroom_started_at is not None
        assert len(session.scalars(select(ClassroomThreadRow)).all()) == 1
    with pytest.raises(AppError) as conflict:
        store.enter_classroom("goal_classroom", "owner", "enter-1", curriculum_version="changed")
    assert conflict.value.code == "IDEMPOTENCY_CONFLICT"
    with confirmed_goal.begin() as session:
        goal = session.get(LearningGoal, "goal_classroom")
        assert goal is not None
        goal.goal_phase = "completed"
    with pytest.raises(AppError) as completed:
        store.enter_classroom("goal_classroom", "owner", "enter-1")
    assert completed.value.code == "STATE_TRANSITION_DENIED"


def test_cross_owner_and_wrong_version_do_not_create_thread(
    confirmed_goal: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalStore()
    with pytest.raises(KeyError):
        store.enter_classroom("goal_classroom", "other", "enter-other")
    with pytest.raises(AppError) as wrong_version:
        store.enter_classroom(
            "goal_classroom", "owner", "enter-wrong", curriculum_version="personal:other:1"
        )
    assert wrong_version.value.code == "GOAL_NOT_CONFIRMED"
    with confirmed_goal() as session:
        goal = session.get(LearningGoal, "goal_classroom")
        assert goal is not None
        assert goal.goal_phase == "confirmed"
        assert session.scalar(select(ClassroomThreadRow)) is None


def test_failed_entry_rolls_back_thread_and_goal(
    confirmed_goal: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalStore()

    def fail_idempotency_insert(*_args: object) -> None:
        raise RuntimeError("injected failure")

    event.listen(IdempotencyRecordRow, "before_insert", fail_idempotency_insert)
    try:
        with pytest.raises(RuntimeError, match="injected failure"):
            store.enter_classroom("goal_classroom", "owner", "enter-fail")
    finally:
        event.remove(IdempotencyRecordRow, "before_insert", fail_idempotency_insert)
    with confirmed_goal() as session:
        goal = session.get(LearningGoal, "goal_classroom")
        assert goal is not None
        assert goal.goal_phase == "confirmed"
        assert goal.classroom_thread_id is None
        assert session.scalar(select(ClassroomThreadRow)) is None
    retry = store.enter_classroom("goal_classroom", "owner", "enter-fail")
    assert retry["goal_phase"] == "studying"


def test_completed_goal_archive_is_atomic_and_terminal(
    confirmed_goal: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalStore()
    with confirmed_goal.begin() as session:
        goal = session.get(LearningGoal, "goal_classroom")
        assert goal is not None
        goal.status = "completed"
        goal.goal_phase = "completed"
    stale = store.get("goal_classroom")
    assert stale is not None
    first = store.archive_goal("goal_classroom", "owner", "archive-1")
    replay = store.archive_goal("goal_classroom", "owner", "archive-1")
    assert first.goal_phase.value == "archived"
    assert replay.goal_phase.value == "archived"
    with confirmed_goal() as session:
        goal = session.get(LearningGoal, "goal_classroom")
        assert goal is not None
        assert goal.status == "archived"
        assert goal.fencing_version == 1
        assert session.scalar(select(ClassroomThreadRow)) is None
    with pytest.raises(AppError) as denied:
        store.archive_goal("goal_classroom", "owner", "archive-2")
    assert denied.value.code == "STATE_TRANSITION_DENIED"
    with pytest.raises(AppError) as stale_write:
        store.put(stale)
    assert stale_write.value.code == "STATE_TRANSITION_DENIED"
    with pytest.raises(AppError) as classroom:
        store.enter_classroom("goal_classroom", "owner", "enter-after-archive")
    assert classroom.value.code == "STATE_TRANSITION_DENIED"


def test_archived_goal_rejects_late_classroom_run_and_job_write(
    confirmed_goal: sessionmaker[Session],
) -> None:
    from app.modules.classroom.adapters.pg_uow import PgClassroomV2Store
    from app.modules.classroom.contracts import AcceptRunCommand
    from app.modules.classroom.public import ClassroomV2Facade

    goal_store = SqlAlchemyGoalStore()
    entry = goal_store.enter_classroom("goal_classroom", "owner", "enter-before-archive")
    classroom_store = PgClassroomV2Store(confirmed_goal)
    facade = ClassroomV2Facade(classroom_store)
    accepted = facade.accept_run(
        owner_user_id="owner",
        thread_id=entry["thread_id"],
        command=AcceptRunCommand(intent="user_turn", input={"text": "hello"}),
        idempotency_key="run-before-archive",
    )
    with confirmed_goal.begin() as session:
        goal = session.get(LearningGoal, "goal_classroom")
        assert goal is not None
        goal.status = "completed"
        goal.goal_phase = "completed"
        thread = session.get(ClassroomThreadRow, entry["thread_id"])
        run = session.get(AgentRunRow, accepted.run_id)
        assert thread is not None and run is not None
        thread.active_run_id = None
        run.status = "succeeded"
    goal_store.archive_goal("goal_classroom", "owner", "archive-after-run")

    with pytest.raises(AppError) as late_run:
        facade.accept_run(
            owner_user_id="owner",
            thread_id=entry["thread_id"],
            command=AcceptRunCommand(intent="user_turn", input={"text": "late"}),
            idempotency_key="run-after-archive",
        )
    assert late_run.value.code == "STATE_TRANSITION_DENIED"

    uow = classroom_store.begin()
    job = uow.get_job(accepted.run_id)
    assert job is not None
    job.status = "done"
    uow.save_job(job)
    with pytest.raises(AppError) as late_job:
        uow.commit()
    assert late_job.value.code == "STATE_TRANSITION_DENIED"
    with confirmed_goal() as session:
        goal = session.get(LearningGoal, "goal_classroom")
        assert goal is not None and goal.goal_phase == "archived"
        thread = session.scalar(select(ClassroomThreadRow))
        assert thread is not None and thread.id == entry["thread_id"]


def test_classroom_thread_cannot_change_goal_or_owner(
    confirmed_goal: sessionmaker[Session],
) -> None:
    from app.modules.classroom.adapters.pg_uow import PgClassroomV2Store

    entry = SqlAlchemyGoalStore().enter_classroom("goal_classroom", "owner", "enter")
    uow = PgClassroomV2Store(confirmed_goal).begin()
    thread = uow.get_thread(entry["thread_id"])
    assert thread is not None
    thread.owner_user_id = "other"
    with pytest.raises(AppError) as rebound:
        uow.save_thread(thread)
    assert rebound.value.code == "STATE_TRANSITION_DENIED"
    uow.rollback()
