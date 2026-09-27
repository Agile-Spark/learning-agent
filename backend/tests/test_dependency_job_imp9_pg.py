"""IMP-9 · dependency_job PG UoW + CAS／SKIP LOCKED 对抗。

≠ SEC／YZ 全绿；≠ 宣称 D-01 关闭（真 PG 未跑绿时仍部分）。
"""

from __future__ import annotations

import os
import threading
import uuid
from collections.abc import Generator
from pathlib import Path

import pytest

from app.core.data_rights import DataRequestStore, reset_data_rights_store_for_tests
from app.core.errors import AppError
from app.modules.dependency_job.adapters.fake_model import FakeCurriculumModelAdapter
from app.modules.dependency_job.contracts import AcceptDependencyJobCommand
from app.modules.dependency_job.public import DependencyJobFacade, reset_dependency_job_facade


@pytest.fixture(autouse=True)
def _reset() -> Generator[None, None, None]:
    reset_data_rights_store_for_tests(DataRequestStore())
    reset_dependency_job_facade()
    yield
    reset_dependency_job_facade()
    reset_data_rights_store_for_tests()


def test_pg_uow_sqlite_skeleton_cas_roundtrip(tmp_path: Path) -> None:
    """PG Repo 骨架：SQLite create_all 下 accept／claim／apply 与 Memory 同语义。"""
    import app.adapters.db.models  # noqa: F401 — register classroom ORM
    import app.modules.dependency_job.adapters.orm  # noqa: F401 — register job ORM
    from app.adapters.db.base import Base
    from app.adapters.db.engine import (
        get_engine,
        get_session_factory,
        init_engine,
        reset_engine_for_tests,
    )
    from app.core.config import get_settings
    from app.modules.dependency_job.adapters.pg_uow import PgDependencyJobStore

    reset_engine_for_tests()
    get_settings.cache_clear()
    db = tmp_path / "imp9_dependency_job.sqlite"
    url = f"sqlite:///{db}"
    init_engine(url)
    engine_factory = get_session_factory()
    assert engine_factory is not None
    engine = get_engine()
    assert engine is not None
    Base.metadata.create_all(engine)

    store = PgDependencyJobStore(engine_factory)
    facade = DependencyJobFacade(store)
    uid = "usr_imp9_skel"
    rid = f"plan_skel_{uuid.uuid4().hex[:8]}"

    facade.ensure_resource(owner_user_id=uid, resource_id=rid, plan_version=1)
    accepted = facade.accept_job(
        owner_user_id=uid,
        command=AcceptDependencyJobCommand(
            task_type="curriculum_model",
            resource_id=rid,
            input_snapshot_ref="snap_skel_v1",
            expected_resource_version=1,
            input={"prompt": "pg"},
        ),
        idempotency_key=str(uuid.uuid4()),
    )
    assert accepted.status == "queued"

    # conflict_reject 在途
    with pytest.raises(AppError) as inflight:
        facade.accept_job(
            owner_user_id=uid,
            command=AcceptDependencyJobCommand(
                task_type="curriculum_model",
                resource_id=rid,
                input_snapshot_ref="snap_other",
                expected_resource_version=1,
            ),
            idempotency_key=str(uuid.uuid4()),
        )
    assert inflight.value.code == "RESOURCE_IN_FLIGHT"

    claim = facade.claim_job(worker_id="w_skel")
    assert claim is not None
    assert claim.job_id == accepted.job_id
    assert claim.fencing_token.startswith("ftok_")

    applied = facade.process_claimed_job(
        claim=claim, model=FakeCurriculumModelAdapter(succeed=True)
    )
    assert applied.apply_status == "applied"
    resource = facade.get_resource(owner_user_id=uid, resource_id=rid)
    assert resource is not None
    assert resource.plan_version == 2
    assert resource.active_job_id is None

    # 冻后拒写（同一 PG facade）
    rights = reset_data_rights_store_for_tests()
    rights.mark_deletion_frozen(uid)
    with pytest.raises(AppError) as frozen:
        facade.ensure_resource(owner_user_id=uid, resource_id=f"{rid}_frozen", plan_version=1)
    assert frozen.value.code == "DELETION_IN_PROGRESS"

    reset_engine_for_tests()
    get_settings.cache_clear()


def test_pg_cas_superseded_sqlite_skeleton(tmp_path: Path) -> None:
    """Application CAS：版本被 bump 后 apply → superseded（PG 路径）。"""
    import app.adapters.db.models  # noqa: F401
    import app.modules.dependency_job.adapters.orm  # noqa: F401
    from app.adapters.db.base import Base
    from app.adapters.db.engine import (
        get_engine,
        get_session_factory,
        init_engine,
        reset_engine_for_tests,
    )
    from app.core.config import get_settings
    from app.modules.dependency_job.adapters.pg_uow import PgDependencyJobStore

    reset_engine_for_tests()
    get_settings.cache_clear()
    db = tmp_path / "imp9_cas.sqlite"
    init_engine(f"sqlite:///{db}")
    factory = get_session_factory()
    assert factory is not None
    engine = get_engine()
    assert engine is not None
    Base.metadata.create_all(engine)

    store = PgDependencyJobStore(factory)
    facade = DependencyJobFacade(store)
    uid = "usr_imp9_cas"
    rid = f"plan_cas_{uuid.uuid4().hex[:8]}"
    facade.ensure_resource(owner_user_id=uid, resource_id=rid, plan_version=1)
    accepted = facade.accept_job(
        owner_user_id=uid,
        command=AcceptDependencyJobCommand(
            task_type="curriculum_model",
            resource_id=rid,
            input_snapshot_ref="snap_cas",
            expected_resource_version=1,
        ),
        idempotency_key=str(uuid.uuid4()),
    )
    claim = facade.claim_job(worker_id="w_cas")
    assert claim is not None

    uow = store.begin()
    resource = uow.get_resource(rid)
    assert resource is not None
    resource.plan_version = 2
    uow.save_resource(resource)
    uow.commit()

    result = facade.process_claimed_job(
        claim=claim, model=FakeCurriculumModelAdapter(succeed=True)
    )
    assert result.apply_status == "superseded"
    assert result.failure_code == "VERSION_MISMATCH"
    job = facade.get_job(accepted.job_id)
    assert job is not None
    assert job.apply_status == "superseded"
    after = facade.get_resource(owner_user_id=uid, resource_id=rid)
    assert after is not None
    assert after.plan_version == 2
    assert after.content_ref is None

    reset_engine_for_tests()
    get_settings.cache_clear()


def test_resolve_factory_memory_without_database_url() -> None:
    """无 DATABASE_URL → Memory；与 IMP-8 classroom factory 对齐。"""
    from app.adapters.db.engine import reset_engine_for_tests
    from app.core.config import get_settings
    from app.modules.dependency_job.adapters.memory import MemoryDependencyJobStore
    from app.modules.dependency_job.adapters.pg_uow import resolve_dependency_job_store_factory

    reset_engine_for_tests()
    get_settings.cache_clear()
    os.environ.pop("DATABASE_URL", None)
    get_settings.cache_clear()
    store = resolve_dependency_job_store_factory()
    assert isinstance(store, MemoryDependencyJobStore)
    forced = resolve_dependency_job_store_factory(force_memory=True)
    assert isinstance(forced, MemoryDependencyJobStore)


def test_resolve_factory_pg_when_engine_ready(tmp_path: Path) -> None:
    """DATABASE_URL + init_engine → PgDependencyJobStore（API／worker 同判据）。"""
    from app.adapters.db.engine import init_engine, reset_engine_for_tests
    from app.core.config import get_settings
    from app.modules.dependency_job.adapters.memory import MemoryDependencyJobStore
    from app.modules.dependency_job.adapters.pg_uow import (
        PgDependencyJobStore,
        resolve_dependency_job_store_factory,
    )

    reset_engine_for_tests()
    get_settings.cache_clear()
    url = f"sqlite:///{tmp_path / 'imp9_factory.sqlite'}"
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    # URL 有但未 init → 仍 Memory（防 silent half-wire）
    assert isinstance(resolve_dependency_job_store_factory(), MemoryDependencyJobStore)
    init_engine(url)
    store = resolve_dependency_job_store_factory()
    assert isinstance(store, PgDependencyJobStore)
    reset_engine_for_tests()
    os.environ.pop("DATABASE_URL", None)
    get_settings.cache_clear()


def test_agent_worker_bootstrap_wires_engine(tmp_path: Path) -> None:
    """agent_worker 启动须 init_engine，否则 drain 会落 Memory 与 API 分裂。"""
    from app.adapters.db.engine import get_session_factory, reset_engine_for_tests
    from app.core.config import get_settings
    from app.core.profiles import get_profile_store_backend
    from app.entrypoints.agent_worker.__main__ import _bootstrap_persistence
    from app.modules.dependency_job.adapters.pg_uow import (
        PgDependencyJobStore,
        resolve_dependency_job_store_factory,
    )
    from app.modules.dependency_job.public import reset_dependency_job_facade

    reset_engine_for_tests()
    reset_dependency_job_facade()
    get_settings.cache_clear()
    url = f"sqlite:///{tmp_path / 'imp9_worker_boot.sqlite'}"
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    _bootstrap_persistence(url)
    assert get_session_factory() is not None
    assert get_profile_store_backend() == "postgres"
    assert isinstance(resolve_dependency_job_store_factory(), PgDependencyJobStore)
    reset_engine_for_tests()
    os.environ.pop("DATABASE_URL", None)
    get_settings.cache_clear()
    reset_dependency_job_facade()


@pytest.mark.skipif(
    not os.environ.get("LA_TEST_DATABASE_URL"),
    reason="CI／本地无 LA_TEST_DATABASE_URL；真 PG SKIP LOCKED／CAS 联测跳过",
)
def test_pg_skip_locked_and_cas_when_real_pg() -> None:
    """可选：真 Postgres 下 claim SKIP LOCKED 对抗 + CAS 应用。"""
    from sqlalchemy import text

    from app.adapters.db.engine import get_session_factory, init_engine, reset_engine_for_tests
    from app.core.config import get_settings
    from app.modules.dependency_job.adapters.orm import CurriculumResourceRow, DependencyJobRow
    from app.modules.dependency_job.adapters.pg_uow import PgDependencyJobStore

    url = os.environ["LA_TEST_DATABASE_URL"]
    reset_engine_for_tests()
    get_settings.cache_clear()
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    init_engine(url)
    factory = get_session_factory()
    assert factory is not None

    # 确保表存在（迁移或 create_all）
    from app.adapters.db.base import Base
    from app.adapters.db.engine import get_engine

    _ = (CurriculumResourceRow, DependencyJobRow)
    engine = get_engine()
    assert engine is not None
    Base.metadata.create_all(engine)

    store = PgDependencyJobStore(factory)
    facade = DependencyJobFacade(store)
    uid = f"usr_pg_live_{uuid.uuid4().hex[:8]}"
    rid = f"plan_live_{uuid.uuid4().hex[:8]}"

    facade.ensure_resource(owner_user_id=uid, resource_id=rid, plan_version=1)
    accepted = facade.accept_job(
        owner_user_id=uid,
        command=AcceptDependencyJobCommand(
            task_type="curriculum_model",
            resource_id=rid,
            input_snapshot_ref="snap_live",
            expected_resource_version=1,
        ),
        idempotency_key=str(uuid.uuid4()),
    )

    # --- SKIP LOCKED 对抗：会话 A 锁住 queued 行，会话 B 应跳过 ---
    session_a = factory()
    session_b = factory()
    try:
        from sqlalchemy import select

        stmt = (
            select(DependencyJobRow)
            .where(
                DependencyJobRow.id == accepted.job_id,
                DependencyJobRow.status == "queued",
            )
            .with_for_update(skip_locked=True)
        )
        locked = session_a.scalars(stmt).first()
        assert locked is not None

        skipped = session_b.scalars(stmt).first()
        assert skipped is None  # SKIP LOCKED：B 看不到 A 锁住的行

        session_a.rollback()
        session_b.rollback()
    finally:
        session_a.close()
        session_b.close()

    # 并发 claim：仅一个 worker 成功
    claims: list[object | None] = [None, None]
    barrier = threading.Barrier(2)

    def _claim(idx: int) -> None:
        barrier.wait(timeout=5)
        claims[idx] = facade.claim_job(worker_id=f"w_live_{idx}")

    t0 = threading.Thread(target=_claim, args=(0,))
    t1 = threading.Thread(target=_claim, args=(1,))
    t0.start()
    t1.start()
    t0.join(timeout=10)
    t1.join(timeout=10)

    won = [c for c in claims if c is not None]
    lost = [c for c in claims if c is None]
    assert len(won) == 1, f"expected exactly one claim, got {claims!r}"
    assert len(lost) == 1
    claim = won[0]
    assert claim is not None

    from app.modules.dependency_job.application.claim_job import DependencyJobClaim

    assert isinstance(claim, DependencyJobClaim)

    # CAS applied
    applied = facade.process_claimed_job(
        claim=claim, model=FakeCurriculumModelAdapter(succeed=True)
    )
    assert applied.apply_status == "applied"
    resource = facade.get_resource(owner_user_id=uid, resource_id=rid)
    assert resource is not None
    assert resource.plan_version == 2

    # 清理本测行（避免污染共享库）
    with factory() as session:
        session.execute(
            text("DELETE FROM dependency_job WHERE owner_user_id = :u"),
            {"u": uid},
        )
        session.execute(
            text("DELETE FROM curriculum_resource WHERE owner_user_id = :u"),
            {"u": uid},
        )
        session.commit()

    reset_engine_for_tests()
    os.environ.pop("DATABASE_URL", None)
    get_settings.cache_clear()
