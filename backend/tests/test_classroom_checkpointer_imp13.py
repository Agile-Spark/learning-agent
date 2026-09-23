"""IMP-13 · Postgres checkpointer 装配／冻检／冒烟。

≠ FZ-05／UAT／演练全绿；真 PG 无 ``LA_TEST_DATABASE_URL`` 时 skip。
"""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest

from app.agents.classroom.checkpointer import (
    assert_checkpoint_writes_allowed,
    assert_no_checkpoint_residue_when_frozen,
    build_memory_checkpointer,
    build_postgres_checkpointer,
    checkpoint_thread_id,
    list_thread_ids_for_user,
    refuse_api_process,
    setup_postgres_checkpointer,
    to_psycopg_conninfo,
)
from app.agents.classroom.graph import ClassroomTeachGraph
from app.core.data_rights import DataRequestStore, reset_data_rights_store_for_tests
from app.core.errors import AppError


@pytest.fixture(autouse=True)
def _reset_rights() -> Generator[None, None, None]:
    reset_data_rights_store_for_tests(DataRequestStore())
    yield
    reset_data_rights_store_for_tests()


def test_to_psycopg_conninfo_strips_sqlalchemy_dialect() -> None:
    assert (
        to_psycopg_conninfo("postgresql+psycopg://u:p@localhost/db")
        == "postgresql://u:p@localhost/db"
    )


def test_checkpoint_thread_id_namespace() -> None:
    assert checkpoint_thread_id(owner_user_id="usr_a", run_id="run_1") == (
        "usr:usr_a:run:run_1"
    )


def test_refuse_api_assembles_postgres() -> None:
    with pytest.raises(RuntimeError, match="api must not assemble"):
        refuse_api_process(service_name="api")
    refuse_api_process(service_name="agent_worker")  # no raise


def test_freeze_blocks_checkpoint_write_path() -> None:
    store = DataRequestStore()
    reset_data_rights_store_for_tests(store)
    uid = "usr_frozen_cp"
    store.mark_deletion_frozen(uid)

    with pytest.raises(AppError) as exc:
        assert_checkpoint_writes_allowed(uid)
    assert exc.value.code == "DELETION_IN_PROGRESS"
    assert exc.value.details.get("surface") == "checkpoint"

    graph = ClassroomTeachGraph(checkpointer=build_memory_checkpointer())
    with pytest.raises(AppError) as gexc:
        graph.run_turn(
            fixed_input={
                "run_id": "run_frozen",
                "owner_user_id": uid,
                "task_semantics": "general_tutor",
            }
        )
    assert gexc.value.code == "DELETION_IN_PROGRESS"


def test_memory_checkpointer_roundtrip_with_owner_namespace() -> None:
    cp = build_memory_checkpointer()
    graph = ClassroomTeachGraph(checkpointer=cp, use_memory_checkpointer=False)
    out = graph.run_turn(
        fixed_input={
            "run_id": "run_mem_ns",
            "owner_user_id": "usr_mem",
            "task_semantics": "general_tutor",
        }
    )
    assert out["status"] == "succeeded"
    threads = list_thread_ids_for_user(cp, "usr_mem")
    assert threads == ["usr:usr_mem:run:run_mem_ns"]


def test_residue_fixture_when_frozen() -> None:
    cp = build_memory_checkpointer()
    graph = ClassroomTeachGraph(checkpointer=cp, use_memory_checkpointer=False)
    uid = "usr_residue"
    graph.run_turn(
        fixed_input={
            "run_id": "run_before_freeze",
            "owner_user_id": uid,
            "task_semantics": "general_tutor",
        }
    )
    store = DataRequestStore()
    reset_data_rights_store_for_tests(store)
    store.mark_deletion_frozen(uid)
    with pytest.raises(AppError) as exc:
        assert_no_checkpoint_residue_when_frozen(cp, uid)
    assert exc.value.code == "CHECKPOINT_RESIDUE_WHILE_FROZEN"


def test_worker_factory_memory_fallback_in_test(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import Settings
    from app.entrypoints.agent_worker.teach_graph import resolve_worker_checkpointer

    monkeypatch.setenv("APP_ENV", "test")
    settings = Settings(
        app_env="test",
        service_name="agent_worker",
        langgraph_database_url=None,
    )
    cp = resolve_worker_checkpointer(settings)
    assert type(cp).__name__ in {"MemorySaver", "InMemorySaver"}


def test_worker_factory_refuses_api_service() -> None:
    from app.core.config import Settings
    from app.entrypoints.agent_worker.teach_graph import build_worker_teach_graph

    settings = Settings(app_env="test", service_name="api", langgraph_database_url=None)
    with pytest.raises(RuntimeError, match="api must not assemble"):
        build_worker_teach_graph(settings)


@pytest.mark.skipif(
    not os.environ.get("LA_TEST_DATABASE_URL"),
    reason="CI／本地无 LA_TEST_DATABASE_URL；真 PG checkpointer 冒烟跳过",
)
def test_postgres_checkpointer_smoke_when_real_pg() -> None:
    url = os.environ["LA_TEST_DATABASE_URL"]
    schema = "langgraph_runtime_test_imp13"
    setup_postgres_checkpointer(url, schema=schema)
    cp = build_postgres_checkpointer(
        url,
        schema=schema,
        service_name="agent_worker",
        run_setup=False,
    )
    graph = ClassroomTeachGraph(checkpointer=cp, use_memory_checkpointer=False)
    out = graph.run_turn(
        fixed_input={
            "run_id": f"run_pg_{os.getpid()}",
            "owner_user_id": "usr_pg_imp13",
            "task_semantics": "general_tutor",
        }
    )
    assert out["status"] == "succeeded"
    threads = list_thread_ids_for_user(cp, "usr_pg_imp13")
    assert any(t.endswith(f"run_pg_{os.getpid()}") for t in threads)
