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
from app.adapters.db.models import (
    ClassroomThreadRow,
    DurableRecord,
    GoalConversationRunRow,
    GoalConversationStateRow,
    GoalConversationTurnRow,
    GoalProfileMaterialRow,
    GoalProfileRow,
    GoalSyllabusNodeRow,
    GoalSyllabusVersionRow,
    LearningGoal,
)
from app.adapters.db.pg_stores import SqlAlchemyGoalProfileStore, SqlAlchemyGoalStore
from app.core.errors import AppError
from app.core.goals import GoalStore, IdempotencyRecord
from app.core.mastery import MasteryEvidenceStore
from app.domain.goal.models import GoalEntity, utc_now
from app.domain.goal.status import GoalStatus
from app.domain.goal.topic import extract_topic
from app.domain.mastery.models import MasteryEvidence, NodeMasteryProjection
from app.modules.classroom.adapters.pg_uow import PgClassroomV2Store, _PgUoW
from app.modules.classroom.contracts import CreateThreadCommand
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


def test_unreconciled_legacy_goal_rejects_store_writes(
    sqlite_store: sessionmaker[Session],
) -> None:
    with sqlite_store() as session:
        goal = session.get(LearningGoal, "goal_a")
        assert goal is not None
        goal.migration_status = "review_required"
        session.commit()
    store = SqlAlchemyGoalStore()
    goal_entity = store.get("goal_a")
    assert goal_entity is not None
    with pytest.raises(AppError) as error:
        store.put(goal_entity)
    assert error.value.code == "MIGRATION_RECONCILIATION_REQUIRED"
    with pytest.raises(AppError) as deletion_error:
        store.begin_deletion("user_a", "goal_a", "delete-legacy")
    assert deletion_error.value.code == "MIGRATION_RECONCILIATION_REQUIRED"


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
    with pytest.raises(AppError) as blocked:
        store.update_from_material(
            user_id="user_a",
            goal_id="goal_a",
            material_cursor="diagnostic:answer-2",
            material={"type": "diagnostic_answer"},
        )
    assert blocked.value.code == "DELETION_IN_PROGRESS"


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


def test_classroom_uow_rejects_unreconciled_goal(
    sqlite_store: sessionmaker[Session],
) -> None:
    with sqlite_store() as session:
        goal = session.get(LearningGoal, "goal_a")
        assert goal is not None
        goal.migration_status = "review_required"
        session.commit()
    store = PgClassroomV2Store(sqlite_store)
    uow = store.begin()
    uow.save_thread(
        ThreadRecord(
            thread_id="thread_legacy",
            goal_id="goal_a",
            owner_user_id="user_a",
            curriculum_version="course_a",
        )
    )
    with pytest.raises(AppError, match="Goal write fence"):
        uow.commit()
    with sqlite_store() as session:
        assert session.get(ClassroomThreadRow, "thread_legacy") is None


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
        quota_policy={"clarification_limit": 13, "fingerprint": "policy-a"},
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
    assert replay.quota_policy == goal.quota_policy
    with sqlite_store() as session:
        saved_goal = session.get(LearningGoal, goal.id)
        assert saved_goal is not None
        assert saved_goal.migration_status == "ready"
    session_view = store.get_creation_session(goal.id, "user_a")
    assert session_view is not None
    assert session_view["clarification_count"] == 1
    assert session_view["in_flight_run_id"] is not None
    assert len(session_view["turns"]) == 1
    assert session_view["turns"][0]["content"] == "Learn SQL"
    assert store.get_creation_session(goal.id, "user_b") is None
    saved = store.save_creation_composer(goal.id, "user_a", "More context", 0)
    assert saved["composer_revision"] == 1
    with pytest.raises(AppError, match="revision"):
        store.save_creation_composer(goal.id, "user_a", "Overwrite", 0)
    with sqlite_store() as session:
        assert session.scalar(select(func.count()).select_from(LearningGoal)) == 2
        assert session.scalar(select(func.count()).select_from(GoalConversationStateRow)) == 1
        assert session.scalar(select(func.count()).select_from(GoalConversationRunRow)) == 1
        assert session.scalar(select(func.count()).select_from(GoalConversationTurnRow)) == 1
        stored_goal = session.get(LearningGoal, goal.id)
        assert stored_goal is not None
        assert stored_goal.quota_policy == goal.quota_policy


def test_sql_goal_conversation_admission_replay_and_reply(
    sqlite_store: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalStore()
    goal = GoalEntity(
        id="goal_conversation",
        owner_user_id="user_a",
        raw_text="学习 SQL",
        status=GoalStatus.diagnosing,
        quota_policy={
            "clarification_warning_at": 2,
            "clarification_limit": 2,
            "outline_adjustment_limit": 1,
        },
    )
    store.put_with_idempotency(
        goal,
        IdempotencyRecord(
            owner_user_id="user_a",
            key="create-conversation",
            request_hash="create-hash",
            route="POST /goals",
            goal_id=goal.id,
            response_status=201,
        ),
    )
    initial = store.get_creation_session(goal.id, "user_a")
    assert initial is not None
    store.finish_conversation_run(initial["in_flight_run_id"], "user_a", "请补充目标", None, False)

    accepted = store.accept_conversation_turn(
        goal.id, "user_a", "clarification", "完成一组查询", "turns", "second", "hash-2"
    )
    assert store.accept_conversation_turn(
        goal.id, "user_a", "clarification", "完成一组查询", "turns", "second", "hash-2"
    ) == accepted
    reply = store.finish_conversation_run(accepted["run_id"], "user_a", "目标足够清晰", None, True)
    assert "剩余可交互次数：0" in reply["content"]
    assert store.finish_conversation_run(
        accepted["run_id"], "user_a", "不同回复", None, False
    ) == reply
    with pytest.raises(AppError) as exhausted:
        store.accept_conversation_turn(
            goal.id, "user_a", "clarification", "额外追问", "turns", "third", "hash-3"
        )
    assert exhausted.value.code == "CLARIFICATION_QUOTA_EXHAUSTED"

    with pytest.raises(AppError) as no_outline:
        store.accept_conversation_turn(
            goal.id, "user_a", "regenerate", "重新生成大纲", "syllabus", "early", "hash-early"
        )
    assert no_outline.value.code == "STATE_TRANSITION_DENIED"
    generated = store.accept_conversation_turn(
        goal.id, "user_a", "generate_initial", "生成大纲", "syllabus", "generate", "hash-g"
    )
    assert generated["adjustment_count"] == 0
    assert store.accept_conversation_turn(
        goal.id, "user_a", "generate_initial", "生成大纲", "syllabus", "generate", "hash-g"
    ) == generated
    store.finish_conversation_run(
        generated["run_id"], "user_a", "大纲已生成", None, True,
        draft_payload=_syllabus_draft(1, "draft_node"),
    )
    adjusted = store.accept_conversation_turn(
        goal.id, "user_a", "outline_adjustment", "修改大纲", "turns", "adjust", "hash-a"
    )
    assert adjusted["adjustment_count"] == 1
    assert store.accept_conversation_turn(
        goal.id, "user_a", "clarification", "完成一组查询", "turns", "second", "hash-2"
    ) == accepted
    store.finish_conversation_run(adjusted["run_id"], "user_a", "调整已受理", None, True)
    with pytest.raises(AppError) as adjustment_exhausted:
        store.accept_conversation_turn(
            goal.id, "user_a", "regenerate", "重新生成大纲", "syllabus", "late", "hash-late"
        )
    assert adjustment_exhausted.value.code == "OUTLINE_ADJUSTMENT_QUOTA_EXHAUSTED"
    with sqlite_store() as session:
        state = session.get(GoalConversationStateRow, goal.id)
        assert state is not None
        assert (state.clarification_count, state.adjustment_count) == (2, 1)
        assert session.scalar(
            select(func.count()).select_from(GoalConversationRunRow).where(
                GoalConversationRunRow.goal_id == goal.id
            )
        ) == 4


def test_sql_topic_completion_is_atomic_and_recoverable(
    sqlite_store: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalStore()
    goal = GoalEntity(
        id="goal_topic_completion",
        owner_user_id="user_a",
        raw_text="想学习",
        status=GoalStatus.diagnosing,
        quota_policy={
            "clarification_warning_at": 1,
            "clarification_limit": 2,
            "outline_adjustment_limit": 1,
            "topic_completion_limit": 1,
        },
    )
    store.put_with_idempotency(
        goal,
        IdempotencyRecord(
            owner_user_id="user_a",
            key="create-topic",
            request_hash="create-topic-hash",
            route="POST /goals",
            goal_id=goal.id,
            response_status=201,
        ),
    )
    initial = store.get_creation_session(goal.id, "user_a")
    assert initial is not None
    assert initial["topic_assessment"] == "absent"
    store.finish_conversation_run(initial["in_flight_run_id"], "user_a", "想学什么？", None, False)
    followup = store.accept_conversation_turn(
        goal.id, "user_a", "clarification", "我也不知道", "turns", "turn", "turn-hash"
    )
    store.finish_conversation_run(followup["run_id"], "user_a", "请补填主题", None, False)
    with pytest.raises(AppError) as missing:
        store.accept_conversation_turn(
            goal.id, "user_a", "generate_initial", "生成大纲", "syllabus", "generate", "hash-g"
        )
    assert missing.value.code == "TOPIC_REQUIRED"

    candidate = extract_topic("I want to learn SQL")
    accepted = store.accept_topic_completion(
        goal.id, "user_a", "I want to learn SQL", candidate,
        "topic-completion", "topic", "topic-hash",
    )
    assert accepted["topic_completion_count"] == 1
    assert store.accept_topic_completion(
        goal.id, "user_a", "I want to learn SQL", candidate,
        "topic-completion", "topic", "topic-hash",
    ) == accepted
    with pytest.raises(AppError) as used:
        store.accept_topic_completion(
            goal.id, "user_a", "I want to learn SQL", candidate,
            "topic-completion", "second-topic", "second-hash",
        )
    assert used.value.code == "TOPIC_COMPLETION_USED"
    restored = store.get_creation_session(goal.id, "user_a")
    assert restored is not None
    assert restored["topic_name"] == "SQL"
    assert restored["topic_source_snippet"] == "SQL"
    assert restored["topic_source_turn_id"] == accepted["turn_id"]
    assert restored["clarification_count"] == 2
    assert restored["adjustment_count"] == 0
    generated = store.accept_conversation_turn(
        goal.id, "user_a", "generate_initial", "生成大纲", "syllabus", "generate", "hash-g"
    )
    assert generated["adjustment_count"] == 0
    store.finish_conversation_run(
        generated["run_id"], "user_a", "大纲已生成", None, True,
        draft_payload=_syllabus_draft(1, "model_node"),
    )
    with pytest.raises(AppError) as stale:
        store.confirm_syllabus(goal.id, "user_a", 2, "confirm", "confirm-hash")
    assert stale.value.code == "VERSION_CONFLICT"
    confirmed = store.confirm_syllabus(goal.id, "user_a", 1, "confirm", "confirm-hash")
    assert confirmed["goal_phase"] == "confirmed"
    assert store.confirm_syllabus(
        goal.id, "user_a", 1, "confirm", "confirm-hash"
    ) == confirmed
    with sqlite_store() as session:
        stored_goal = session.get(LearningGoal, goal.id)
        assert stored_goal is not None
        assert stored_goal.confirmed_version == 1
        assert stored_goal.goal_phase == "confirmed"
        assert session.scalar(
            select(func.count()).select_from(GoalConversationTurnRow).where(
                GoalConversationTurnRow.goal_id == goal.id,
                GoalConversationTurnRow.kind == "topic_completion",
            )
        ) == 1


def test_sql_failed_initial_generation_retry_tracks_source_request(
    sqlite_store: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalStore()
    goal = GoalEntity(
        id="goal_generation_retry",
        owner_user_id="user_a",
        raw_text="学习 SQL",
        status=GoalStatus.diagnosing,
        quota_policy={
            "clarification_warning_at": 10,
            "clarification_limit": 13,
            "outline_adjustment_limit": 5,
        },
    )
    store.put_with_idempotency(
        goal,
        IdempotencyRecord(
            owner_user_id="user_a",
            key="create-retry",
            request_hash="create-retry-hash",
            route="POST /goals",
            goal_id=goal.id,
            response_status=201,
        ),
    )
    initial = store.get_creation_session(goal.id, "user_a")
    assert initial is not None
    store.finish_conversation_run(initial["in_flight_run_id"], "user_a", "可以生成", None, True)
    first = store.accept_conversation_turn(
        goal.id, "user_a", "generate_initial", "生成大纲", "syllabus", "first", "first-hash"
    )
    claimed = store.claim_next_conversation_run("test_worker", 240)
    assert claimed is not None and claimed["run_id"] == first["run_id"]
    store.fail_conversation_run(
        claimed["run_id"], "user_a", claimed["lease_token"], "UPSTREAM_TIMEOUT"
    )
    restored = store.get_creation_session(goal.id, "user_a")
    assert restored is not None
    assert restored["last_failed_generation_request_id"] == "first"
    with pytest.raises(AppError) as no_reference:
        store.accept_conversation_turn(
            goal.id, "user_a", "generate_initial", "生成大纲", "syllabus", "retry", "retry-hash"
        )
    assert no_reference.value.code == "STATE_TRANSITION_DENIED"
    retried = store.accept_conversation_turn(
        goal.id, "user_a", "generate_initial", "生成大纲", "syllabus", "retry", "retry-hash",
        retry_of_request_id="first",
    )
    assert retried["adjustment_count"] == 0
    with sqlite_store() as session:
        turns = session.scalars(
            select(GoalConversationTurnRow).where(
                GoalConversationTurnRow.goal_id == goal.id,
                GoalConversationTurnRow.kind == "generate_initial",
            )
        ).all()
        assert len(turns) == 2
        assert turns[-1].retry_of_request_id == "first"


def _syllabus_draft(version: int, node_id: str) -> dict[str, object]:
    return {
        "schema_version": "SyllabusDraftV1",
        "goal": "学习 SQL",
        "title": "SQL 入门",
        "version": version,
        "nodes": [
            {
                "node_id": node_id,
                "order": 1,
                "title": "查询基础",
                "description": "通过实例理解基本查询。",
                "suggested_learning_time": 30,
                "difficulty": "easy",
                "knowledge_points": [
                    {"name": "表", "description": "理解表结构。"},
                    {"name": "字段", "description": "识别字段。"},
                    {"name": "查询", "description": "使用查询语句。"},
                ],
                "lesson_script": (
                    "这一节先认识表和字段，再编写简单的查询语句，"
                    "观察输入与输出，并通过修改条件验证查询结果是否正确。"
                ),
            }
        ],
        "completion_project": "编写一组 SQL 查询并说明每条查询的结果和验证方法。",
    }


def test_syllabus_versions_are_immutable_and_owner_scoped(
    sqlite_store: sessionmaker[Session],
) -> None:
    store = SqlAlchemyGoalStore()
    draft = _syllabus_draft(2, "node_a")
    goal = GoalEntity(
        id="goal_a",
        owner_user_id="user_a",
        raw_text="学习 SQL",
        status=GoalStatus.awaiting_confirmation,
        plan_json={"flow": "mvp54", "plan_version": 2, "draft": draft},
    )
    first = store.put(goal)
    assert first.current_draft_version == 2
    assert store.get_syllabus_version("goal_a", "user_b", 2) is None
    assert store.get_syllabus_version("goal_a", "user_a", 2) == draft

    draft["title"] = "同版本篡改"
    with pytest.raises(AppError, match="immutable"):
        store.put(goal)
    assert store.get_syllabus_version("goal_a", "user_a", 2) is not None

    next_draft = _syllabus_draft(3, "node_b")
    goal.plan_json = {"flow": "mvp54", "plan_version": 3, "draft": next_draft}
    goal.confirmed_version = 3
    confirmed = store.put(goal)
    assert confirmed.current_draft_version == confirmed.confirmed_version == 3
    with sqlite_store() as session:
        assert session.scalar(select(func.count()).select_from(GoalSyllabusVersionRow)) == 2
        assert session.scalar(select(func.count()).select_from(GoalSyllabusNodeRow)) == 2


def test_memory_store_keeps_immutable_syllabus_versions() -> None:
    store = GoalStore()
    draft = _syllabus_draft(2, "node_a")
    goal = GoalEntity(
        id="goal_memory",
        owner_user_id="user_a",
        raw_text="学习 SQL",
        status=GoalStatus.awaiting_confirmation,
        plan_json={"flow": "mvp54", "plan_version": 2, "draft": draft},
    )
    assert store.put(goal).current_draft_version == 2
    draft["title"] = "外部修改"
    persisted = store.get_syllabus_version("goal_memory", "user_a", 2)
    assert persisted is not None and persisted["title"] == "SQL 入门"
    with pytest.raises(AppError, match="immutable"):
        store.put(goal)
    assert store.get_syllabus_version("goal_memory", "user_b", 2) is None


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


def test_soft_delete_preserves_goal_profile_and_learning_data(
    sqlite_store: sessionmaker[Session],
) -> None:
    profile_store = SqlAlchemyGoalProfileStore()
    profile_store.initialize(user_id="user_a", goal_id="goal_a", profile_version=1, payload={})
    upsert_durable(
        kind="mastery_projection",
        doc_id="user_a:goal_a:react",
        owner_user_id="user_a",
        payload={"goal_id": "goal_a", "node_id": "react"},
    )
    store = SqlAlchemyGoalStore()
    request, created = store.begin_deletion("user_a", "goal_a", "soft-delete-key")
    assert created is True
    assert store.delete_goal("goal_a", "user_a") is True
    deletion = store.get_deletion(request.request_id, "user_a")
    assert deletion is not None
    assert deletion.status == "deleted"

    with sqlite_store() as session:
        goal = session.get(LearningGoal, "goal_a")
        assert goal is not None
        assert goal.goal_phase == "deleted"
        assert goal.lifecycle_status == "soft_deleted"
        assert goal.deleted_at is not None
        assert session.get(GoalProfileRow, {"user_id": "user_a", "goal_id": "goal_a"})
        assert session.get(DurableRecord, ("mastery_projection", "user_a:goal_a:react")) is not None
    assert profile_store.get("user_a", "goal_a") is not None
    with pytest.raises(AppError) as deleted_write:
        profile_store.update_from_material(
            user_id="user_a",
            goal_id="goal_a",
            material_cursor="late:deleted",
            material={"type": "learning_event"},
        )
    assert deleted_write.value.code == "STATE_TRANSITION_DENIED"


def test_archived_goal_profile_is_read_only(
    sqlite_store: sessionmaker[Session],
) -> None:
    profile_store = SqlAlchemyGoalProfileStore()
    profile_store.initialize(user_id="user_a", goal_id="goal_a", profile_version=1, payload={})
    with sqlite_store.begin() as session:
        goal = session.get(LearningGoal, "goal_a")
        assert goal is not None
        goal.status = "completed"
        goal.goal_phase = "completed"
    SqlAlchemyGoalStore().archive_goal("goal_a", "user_a", "archive-profile")
    assert profile_store.get("user_a", "goal_a") is not None
    with pytest.raises(AppError) as archived_write:
        profile_store.update_from_material(
            user_id="user_a",
            goal_id="goal_a",
            material_cursor="late:archived",
            material={"type": "learning_event"},
        )
    assert archived_write.value.code == "STATE_TRANSITION_DENIED"


def test_pending_goal_cannot_create_classroom_thread(
    sqlite_store: sessionmaker[Session],
) -> None:
    facade = ClassroomV2Facade(PgClassroomV2Store(sqlite_store))
    with pytest.raises(AppError) as error:
        facade.create_thread(
            owner_user_id="user_a",
            command=CreateThreadCommand(goal_id="goal_a", curriculum_version="course_a"),
        )
    assert error.value.code == "STATE_TRANSITION_DENIED"
    with sqlite_store() as session:
        goal = session.get(LearningGoal, "goal_a")
        assert goal is not None and goal.lifecycle_status == "active"
