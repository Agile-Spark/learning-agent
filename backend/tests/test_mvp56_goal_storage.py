"""Goal-scoped storage and write-fence regressions."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.base import Base
from app.adapters.db.durable import upsert_durable
from app.adapters.db.durable_codec import _split
from app.adapters.db.engine import (
    get_engine,
    get_session_factory,
    init_engine,
    reset_engine_for_tests,
)
from app.adapters.db.models import GoalProfileMaterialRow, LearningGoal
from app.adapters.db.pg_stores import SqlAlchemyGoalProfileStore, SqlAlchemyGoalStore
from app.core.errors import AppError
from app.core.goals import IdempotencyRecord
from app.core.mastery import MasteryEvidenceStore
from app.domain.goal.models import GoalEntity, utc_now
from app.domain.goal.status import GoalStatus
from app.domain.mastery.models import MasteryEvidence, NodeMasteryProjection
from app.modules.classroom.adapters.pg_uow import PgClassroomV2Store, _PgUoW
from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
from app.modules.classroom.ports import ThreadRecord
from app.modules.classroom.public import ClassroomV2Facade


@pytest.fixture()
def sqlite_store(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    reset_engine_for_tests()
    init_engine(f"sqlite:///{tmp_path / 'mvp56.sqlite'}")
    engine = get_engine()
    factory = get_session_factory()
    assert engine is not None and factory is not None
    Base.metadata.create_all(engine)
    with factory() as session:
        session.add(
            LearningGoal(
                id="goal_a",
                owner_user_id="user_a",
                raw_text="Learn APIs",
                status="diagnosing",
                parsed_fields={},
            )
        )
        session.commit()
    yield factory
    reset_engine_for_tests()


def test_goal_profile_material_is_durable_idempotent_and_fenced(
    sqlite_store: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalProfileStore()
    store.initialize(user_id="user_a", goal_id="goal_a", profile_version=1, payload={})
    first = store.update_from_material(
        user_id="user_a",
        goal_id="goal_a",
        material_cursor="diagnostic:answer-1",
        material={"type": "diagnostic_answer", "answer_hash": "hash"},
    )
    replay = store.update_from_material(
        user_id="user_a",
        goal_id="goal_a",
        material_cursor="diagnostic:answer-1",
        material={"type": "diagnostic_answer", "answer_hash": "hash"},
    )
    assert first.profile_version == replay.profile_version == 2
    assert len(replay.payload["materials"]) == 1
    with sqlite_store() as session:
        assert session.scalar(select(func.count()).select_from(GoalProfileMaterialRow)) == 1
        goal = session.get(LearningGoal, "goal_a")
        assert goal is not None
        goal.lifecycle_status = "deleting"
        session.commit()
    with pytest.raises(KeyError):
        store.update_from_material(
            user_id="user_a",
            goal_id="goal_a",
            material_cursor="diagnostic:answer-2",
            material={"type": "diagnostic_answer"},
        )


def test_classroom_uow_rejects_flush_before_goal_fence(
    sqlite_store: sessionmaker[Session],
) -> None:
    store = PgClassroomV2Store(sqlite_store)
    uow = store.begin()
    assert isinstance(uow, _PgUoW)
    uow.save_thread(
        ThreadRecord(
            thread_id="thread_a",
            goal_id="goal_a",
            owner_user_id="user_a",
            curriculum_version="course_a",
        )
    )
    uow._session.flush()
    uow._session.execute(
        update(LearningGoal)
        .where(LearningGoal.id == "goal_a")
        .values(lifecycle_status="deleting")
    )
    with pytest.raises(AppError, match="Goal write fence"):
        uow.commit()


def test_goal_create_and_idempotency_record_commit_together(
    sqlite_store: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalStore()
    now = utc_now()
    goal = GoalEntity(
        id="goal_atomic",
        owner_user_id="user_a",
        raw_text="Learn SQL",
        status=GoalStatus.diagnosing,
        parsed_fields={},
        created_at=now,
        updated_at=now,
    )
    record = IdempotencyRecord(
        owner_user_id="user_a",
        key="atomic-key",
        request_hash="hash-a",
        route="POST /goals",
        goal_id=goal.id,
        response_status=201,
    )
    first, created = store.put_with_idempotency(goal, record)
    replay, replay_created = store.put_with_idempotency(goal, record)
    assert created is True
    assert replay_created is False
    assert replay.id == first.id
    with sqlite_store() as session:
        assert session.scalar(select(func.count()).select_from(LearningGoal)) == 2


def test_mastery_evidence_and_durable_ids_are_goal_scoped() -> None:
    store = MasteryEvidenceStore()
    for goal_id in ("goal_a", "goal_b"):
        store.append(
            MasteryEvidence(
                id=f"evidence_{goal_id}",
                user_id="user_a",
                node_id="react",
                layer="can_do",
                goal_id=goal_id,
            )
        )
    assert [row.id for row in store.list_for_node("user_a", "react", "goal_a")] == [
        "evidence_goal_a"
    ]
    assert [row.id for row in store.list_for_node("user_a", "react", "goal_b")] == [
        "evidence_goal_b"
    ]
    ids = [
        _split(
            "mastery_projection",
            NodeMasteryProjection(
                user_id="user_a",
                node_id="react",
                goal_id=goal_id,
                dimensions={},
                score=0,
            ),
            {},
        )[0]
        for goal_id in ("goal_a", "goal_b")
    ]
    assert len(set(ids)) == 2


def test_durable_write_rejects_deleted_goal(sqlite_store: sessionmaker[Session]) -> None:
    upsert_durable(
        kind="mastery_projection",
        doc_id="user_a:goal_a:react",
        owner_user_id="user_a",
        payload={"goal_id": "goal_a", "node_id": "react"},
    )
    with sqlite_store() as session:
        goal = session.get(LearningGoal, "goal_a")
        assert goal is not None
        goal.lifecycle_status = "deleting"
        session.commit()
    with pytest.raises(AppError) as error:
        upsert_durable(
            kind="mastery_projection",
            doc_id="user_a:goal_a:react",
            owner_user_id="user_a",
            payload={"goal_id": "goal_a", "node_id": "react"},
        )
    assert error.value.code == "STALE_FENCING"


def test_deletion_preflight_leaves_active_goal_available(
    sqlite_store: sessionmaker[Session],
) -> None:
    facade = ClassroomV2Facade(PgClassroomV2Store(sqlite_store))
    thread = facade.create_thread(
        owner_user_id="user_a",
        command=CreateThreadCommand(goal_id="goal_a", curriculum_version="course_a"),
    )
    facade.accept_run(
        owner_user_id="user_a",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={"text": "hello"}),
        idempotency_key="run-key",
    )
    with pytest.raises(AppError) as error:
        SqlAlchemyGoalStore().begin_deletion("user_a", "goal_a", "delete-key")
    assert error.value.code == "DELETE_NOT_READY"
    with sqlite_store() as session:
        goal = session.get(LearningGoal, "goal_a")
        assert goal is not None and goal.lifecycle_status == "active"
