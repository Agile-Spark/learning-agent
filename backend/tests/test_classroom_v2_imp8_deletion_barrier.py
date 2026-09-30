"""IMP-8c · classroom v2 删除写屏障 + PG UoW 骨架对拍。

≠ SEC／H1 证据关闭；≠ 宣称 D-01 全表迁 PG 已完。
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Generator
from pathlib import Path

import pytest

from app.core.data_rights import (
    DataRequestStore,
    assert_user_writes_allowed,
    reset_data_rights_store_for_tests,
)
from app.core.errors import AppError
from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
from app.modules.classroom.public import reset_classroom_v2_facade
from tests.helpers.f6_deletion_barrier import FakeDeletionWriteBarrier


@pytest.fixture(autouse=True)
def _reset_stores() -> Generator[None, None, None]:
    reset_data_rights_store_for_tests(DataRequestStore())
    reset_classroom_v2_facade()
    yield
    reset_classroom_v2_facade()
    reset_data_rights_store_for_tests()


def test_v2_journal_reject_when_deletion_frozen() -> None:
    """冻后拒 accept／journal 权威写（Memory 必绿 · D-03／MAP-12）。"""
    facade = reset_classroom_v2_facade()
    uid = "usr_imp8_freeze"
    thread = facade.create_thread(
        owner_user_id=uid,
        command=CreateThreadCommand(goal_id="g_imp8_a", curriculum_version="cv1"),
        thread_id="cth_imp8_a",
    )

    store = reset_data_rights_store_for_tests()
    store.mark_deletion_frozen(uid)

    with pytest.raises(AppError) as exc:
        facade.accept_run(
            owner_user_id=uid,
            thread_id=thread.thread_id,
            command=AcceptRunCommand(intent="user_turn", input={"text": "x"}),
            idempotency_key=str(uuid.uuid4()),
        )
    assert exc.value.code == "DELETION_IN_PROGRESS"
    assert exc.value.status_code == 409
    assert exc.value.details.get("surface") == "journal"

    # 无新 journal 事件
    events = facade.list_journal(thread.thread_id)
    assert events == []


def test_v2_barrier_pairs_with_fake_fixture() -> None:
    """与 FakeDeletionWriteBarrier 对拍：同码 DELETION_IN_PROGRESS／409。"""
    uid = "usr_imp8_pair"
    fake = FakeDeletionWriteBarrier(refuse_window_seconds=60.0)
    fake.freeze(uid)

    with pytest.raises(AppError) as fake_exc:
        fake.assert_writes_allowed(uid, "journal")
    assert fake_exc.value.code == "DELETION_IN_PROGRESS"
    assert fake_exc.value.status_code == 409

    store = reset_data_rights_store_for_tests()
    store.mark_deletion_frozen(uid)
    with pytest.raises(AppError) as prod_exc:
        assert_user_writes_allowed(uid, surface="journal")
    assert prod_exc.value.code == fake_exc.value.code
    assert prod_exc.value.status_code == fake_exc.value.status_code
    assert prod_exc.value.details.get("surface") == "journal"

    # v2 Run 写路径同样拒
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_other_ok",
        command=CreateThreadCommand(goal_id="g_imp8_ok", curriculum_version="cv1"),
        thread_id="cth_imp8_ok",
    )
    # 未冻用户可写
    accepted = facade.accept_run(
        owner_user_id="usr_other_ok",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    assert accepted.status == "queued"

    # 冻用户建 thread 也拒（business 面）
    with pytest.raises(AppError) as create_exc:
        facade.create_thread(
            owner_user_id=uid,
            command=CreateThreadCommand(goal_id="g_imp8_frozen", curriculum_version="cv1"),
            thread_id="cth_imp8_frozen",
        )
    assert create_exc.value.code == "DELETION_IN_PROGRESS"
    assert create_exc.value.details.get("surface") == "business"


def test_tool_dispatch_rejects_before_side_effect_counter() -> None:
    facade = reset_classroom_v2_facade()
    uid = "usr_imp8_tool_freeze"
    thread = facade.create_thread(
        owner_user_id=uid,
        command=CreateThreadCommand(goal_id="g_imp8_tool", curriculum_version="cv1"),
        thread_id="cth_imp8_tool",
    )
    accepted = facade.accept_run(
        owner_user_id=uid,
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    before = facade.tool_action_stats()
    reset_data_rights_store_for_tests().mark_deletion_frozen(uid)

    with pytest.raises(AppError) as exc:
        facade.dispatch_tool(
            run_id=accepted.run_id,
            tool_name="practice_lookup",
            semantic_slot="imp8.freeze",
        )

    assert exc.value.code == "DELETION_IN_PROGRESS"
    assert facade.tool_action_stats() == before


def test_pg_uow_roundtrip_sqlite_skeleton(tmp_path: Path) -> None:
    """PG Repo 骨架：SQLite create_all 下 thread＋run＋journal 同事务可写可读。

    真 PG ``FOR UPDATE SKIP LOCKED`` 需 LA_TEST_DATABASE_URL；本测证明 UoW 形状。
    """
    import app.adapters.db.models  # noqa: F401 — register ORM
    from app.adapters.db.base import Base
    from app.adapters.db.engine import get_session_factory, init_engine, reset_engine_for_tests
    from app.core.config import get_settings
    from app.modules.classroom.adapters.pg_uow import PgClassroomV2Store
    from app.modules.classroom.public import ClassroomV2Facade

    reset_engine_for_tests()
    get_settings.cache_clear()
    db = tmp_path / "imp8_classroom_v2.sqlite"
    url = f"sqlite:///{db}"
    init_engine(url)
    engine_factory = get_session_factory()
    assert engine_factory is not None
    from app.adapters.db.engine import get_engine

    engine = get_engine()
    assert engine is not None
    Base.metadata.create_all(engine)

    store = PgClassroomV2Store(engine_factory)
    facade = ClassroomV2Facade(store)
    uid = "usr_pg_skel"
    goal = f"g_pg_{uuid.uuid4().hex[:8]}"
    from app.adapters.db.models import LearningGoal

    with engine_factory() as session:
        session.add(
            LearningGoal(
                id=goal,
                owner_user_id=uid,
                raw_text="PG classroom test",
                status="active",
                goal_phase="studying",
                parsed_fields={},
            )
        )
        session.commit()
    thread = facade.create_thread(
        owner_user_id=uid,
        command=CreateThreadCommand(goal_id=goal, curriculum_version="cv_pg"),
        thread_id=f"cth_pg_{uuid.uuid4().hex[:8]}",
    )
    accepted = facade.accept_run(
        owner_user_id=uid,
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={"text": "pg"}),
        idempotency_key=str(uuid.uuid4()),
    )
    events = facade.list_journal(thread.thread_id)
    assert len(events) == 1
    assert events[0].event_type == "run.accepted"
    assert events[0].run_id == accepted.run_id

    # 冻后拒写（同一 PG facade）
    rights = reset_data_rights_store_for_tests()
    rights.mark_deletion_frozen(uid)
    with pytest.raises(AppError) as frozen:
        facade.accept_run(
            owner_user_id=uid,
            thread_id=thread.thread_id,
            command=AcceptRunCommand(intent="request_help", input={}),
            idempotency_key=str(uuid.uuid4()),
        )
    assert frozen.value.code == "DELETION_IN_PROGRESS"

    reset_engine_for_tests()
    get_settings.cache_clear()


@pytest.mark.skipif(
    not os.environ.get("LA_TEST_DATABASE_URL"),
    reason="CI／本地无 LA_TEST_DATABASE_URL；真 PG SKIP LOCKED 联测跳过",
)
def test_pg_skip_locked_claim_when_real_pg() -> None:
    """可选：真 Postgres 下 claim 走 SKIP LOCKED（需外部 URL）。"""
    from sqlalchemy import text

    from app.adapters.db.engine import get_session_factory, init_engine, reset_engine_for_tests
    from app.core.config import get_settings
    from app.modules.classroom.adapters.pg_uow import PgClassroomV2Store
    from app.modules.classroom.public import ClassroomV2Facade

    url = os.environ["LA_TEST_DATABASE_URL"]
    reset_engine_for_tests()
    get_settings.cache_clear()
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    init_engine(url)
    factory = get_session_factory()
    assert factory is not None
    facade = ClassroomV2Facade(PgClassroomV2Store(factory))
    uid = f"usr_pg_live_{uuid.uuid4().hex[:8]}"
    goal = f"g_live_{uuid.uuid4().hex[:8]}"
    from app.adapters.db.models import LearningGoal

    with factory() as session:
        session.add(
            LearningGoal(
                id=goal,
                owner_user_id=uid,
                raw_text="PG classroom test",
                status="active",
                goal_phase="studying",
                parsed_fields={},
            )
        )
        session.commit()
    thread = facade.create_thread(
        owner_user_id=uid,
        command=CreateThreadCommand(goal_id=goal, curriculum_version="cv"),
    )
    facade.accept_run(
        owner_user_id=uid,
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    claim = facade.claim_run(worker_id="w_pg_live")
    assert claim is not None
    assert claim.fencing_token >= 1

    # 清理本测行（避免污染共享库）
    with factory() as session:
        session.execute(
            text(
                "DELETE FROM classroom_event_journal WHERE thread_id IN "
                "(SELECT id FROM classroom_thread WHERE owner_user_id = :u)"
            ),
            {"u": uid},
        )
        session.execute(
            text(
                "DELETE FROM agent_attempt WHERE run_id IN "
                "(SELECT id FROM agent_run WHERE owner_user_id = :u)"
            ),
            {"u": uid},
        )
        session.execute(
            text("DELETE FROM agent_run WHERE owner_user_id = :u"),
            {"u": uid},
        )
        session.execute(
            text("DELETE FROM classroom_thread WHERE owner_user_id = :u"),
            {"u": uid},
        )
        session.commit()

    reset_engine_for_tests()
    os.environ.pop("DATABASE_URL", None)
    get_settings.cache_clear()
