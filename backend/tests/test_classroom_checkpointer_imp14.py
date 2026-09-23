"""IMP-14 · AsyncPostgresSaver 装配／ainvoke／拒 sync 假绿。

≠ FZ-05／UAT／演练全绿；真 PG 无 ``LA_TEST_DATABASE_URL``／``LANGGRAPH_DATABASE_URL`` 时 skip。
"""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

import pytest

from app.agents.classroom.checkpointer import (
    alist_thread_ids_for_user,
    build_async_postgres_checkpointer,
    build_memory_checkpointer,
    is_async_postgres_checkpointer,
    refuse_api_process,
    setup_async_postgres_checkpointer,
)
from app.agents.classroom.graph import ClassroomTeachGraph
from app.core.data_rights import DataRequestStore, reset_data_rights_store_for_tests
from app.core.errors import AppError
from app.entrypoints.agent_worker.async_runtime import reset_worker_loop_for_tests


@pytest.fixture(autouse=True)
def _reset_rights_and_loop() -> Generator[None, None, None]:
    reset_data_rights_store_for_tests(DataRequestStore())
    reset_worker_loop_for_tests()
    yield
    reset_data_rights_store_for_tests()
    reset_worker_loop_for_tests()


def _real_pg_url() -> str | None:
    return (
        os.environ.get("LA_TEST_DATABASE_URL", "").strip()
        or os.environ.get("LANGGRAPH_DATABASE_URL", "").strip()
        or None
    )


def test_refuse_api_still_blocks() -> None:
    with pytest.raises(RuntimeError, match="api must not assemble"):
        refuse_api_process(service_name="api")


def test_memory_arun_turn_roundtrip() -> None:
    cp = build_memory_checkpointer()
    graph = ClassroomTeachGraph(checkpointer=cp, use_memory_checkpointer=False)

    async def _run() -> dict[str, Any]:
        return await graph.arun_turn(
            fixed_input={
                "run_id": "run_mem_async",
                "owner_user_id": "usr_mem_a",
                "task_semantics": "general_tutor",
            }
        )

    import asyncio

    out = asyncio.run(_run())
    assert out["status"] == "succeeded"


def test_invoke_refuses_when_marked_async_saver(monkeypatch: pytest.MonkeyPatch) -> None:
    cp = build_memory_checkpointer()
    teach = ClassroomTeachGraph(checkpointer=cp, use_memory_checkpointer=False)
    # Patch on imported module object（勿用字符串路径：包内同名 ``graph`` 工厂会抢解析）
    import app.agents.classroom.graph as graph_mod

    monkeypatch.setattr(
        graph_mod,
        "is_async_postgres_checkpointer",
        lambda _cp: True,
    )
    with pytest.raises(RuntimeError, match="requires ainvoke"):
        teach.run_turn(
            fixed_input={
                "run_id": "run_fake_async",
                "owner_user_id": "usr_x",
                "task_semantics": "general_tutor",
            }
        )


def test_adapter_ainvoke_memory() -> None:
    import asyncio
    from datetime import UTC, datetime, timedelta

    from app.modules.classroom.adapters.teach_graph_skeleton import SkeletonTeachGraphAdapter
    from app.modules.classroom.ports.teach_graph import TeachGraphRequest
    from app.runtime.contracts import ExecutionGrant

    agent = ClassroomTeachGraph(
        checkpointer=build_memory_checkpointer(),
        use_memory_checkpointer=False,
    )
    adapter = SkeletonTeachGraphAdapter(agent=agent)
    grant = ExecutionGrant(
        run_id="run_a",
        attempt_no=1,
        fencing_token=1,
        worker_id="w",
        lease_until=datetime.now(UTC) + timedelta(seconds=30),
    )
    req = TeachGraphRequest(
        grant=grant,
        run_id="run_a",
        thread_id="cth_a",
        attempt_no=1,
        fencing_token=1,
        task_semantics="general_tutor",
        fixed_input={"task_semantics": "general_tutor", "run_id": "run_a"},
    )
    result = asyncio.run(adapter.ainvoke(req))
    assert result.terminal_status == "succeeded"


def test_worker_resolve_memory_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings
    from app.entrypoints.agent_worker.teach_graph import resolve_worker_checkpointer

    settings = Settings(
        app_env="test",
        service_name="agent_worker",
        langgraph_database_url=None,
    )
    cp = resolve_worker_checkpointer(settings)
    assert type(cp).__name__ in {"MemorySaver", "InMemorySaver"}
    assert not is_async_postgres_checkpointer(cp)


def test_freeze_blocks_arun_turn() -> None:
    import asyncio

    store = DataRequestStore()
    reset_data_rights_store_for_tests(store)
    uid = "usr_frozen_async"
    store.mark_deletion_frozen(uid)
    graph = ClassroomTeachGraph(checkpointer=build_memory_checkpointer())

    async def _run() -> None:
        await graph.arun_turn(
            fixed_input={
                "run_id": "run_frozen_a",
                "owner_user_id": uid,
                "task_semantics": "general_tutor",
            }
        )

    with pytest.raises(AppError) as exc:
        asyncio.run(_run())
    assert exc.value.code == "DELETION_IN_PROGRESS"


@pytest.mark.skipif(
    not _real_pg_url(),
    reason="CI／本地无 LA_TEST_DATABASE_URL／LANGGRAPH_DATABASE_URL；真 PG async 冒烟跳过",
)
def test_async_postgres_checkpointer_smoke_when_real_pg() -> None:
    import asyncio

    url = _real_pg_url()
    assert url is not None
    schema = "langgraph_runtime_test_imp14"

    async def _smoke() -> None:
        await setup_async_postgres_checkpointer(url, schema=schema)
        cp = await build_async_postgres_checkpointer(
            url,
            schema=schema,
            service_name="agent_worker",
            run_setup=False,
        )
        assert is_async_postgres_checkpointer(cp)
        graph = ClassroomTeachGraph(checkpointer=cp, use_memory_checkpointer=False)
        with pytest.raises(RuntimeError, match="requires ainvoke"):
            graph.run_turn(
                fixed_input={
                    "run_id": f"run_pg_sync_refuse_{os.getpid()}",
                    "owner_user_id": "usr_pg_imp14",
                    "task_semantics": "general_tutor",
                }
            )
        out = await graph.arun_turn(
            fixed_input={
                "run_id": f"run_pg_async_{os.getpid()}",
                "owner_user_id": "usr_pg_imp14",
                "task_semantics": "general_tutor",
            }
        )
        assert out["status"] == "succeeded"
        threads = await alist_thread_ids_for_user(cp, "usr_pg_imp14")
        assert any(t.endswith(f"run_pg_async_{os.getpid()}") for t in threads)

    asyncio.run(_smoke())
