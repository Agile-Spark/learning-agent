"""agent_worker 教学图装配（IMP-13c／IMP-14）：Postgres checkpointer 仅此进程注入。

API 进程禁止调用本模块装配生产 checkpointer／持模型钥（L1）。
配置缺省时：仅 local／development／dev／test 回退 Memory，并打 warning。

有 ``LANGGRAPH_DATABASE_URL`` 时默认 ``AsyncPostgresSaver``（粘滞 loop + ainvoke）。
"""

from __future__ import annotations

import logging

from app.agents.classroom.checkpointer import (
    DEFAULT_LANGGRAPH_SCHEMA,
    build_async_postgres_checkpointer,
    build_memory_checkpointer,
    build_postgres_checkpointer,
    refuse_api_process,
)
from app.agents.classroom.graph import ClassroomTeachGraph
from app.core.config import LOCAL_LIKE_ENVS, Settings, get_settings
from app.entrypoints.agent_worker.async_runtime import run_on_worker_loop
from app.modules.classroom.adapters.teach_graph_skeleton import SkeletonTeachGraphAdapter
from app.modules.classroom.ports.teach_graph import TeachGraphPort

logger = logging.getLogger(__name__)


async def resolve_worker_checkpointer_async(settings: Settings) -> object:
    """异步解析 checkpointer；有 DSN → AsyncPostgresSaver；prod 无 DSN → 拒启。"""
    refuse_api_process(service_name=settings.service_name)
    schema = (settings.langgraph_runtime_schema or DEFAULT_LANGGRAPH_SCHEMA).strip()
    dsn = (settings.langgraph_database_url or "").strip() or None
    if dsn:
        return await build_async_postgres_checkpointer(
            dsn,
            schema=schema,
            service_name=settings.service_name,
            run_setup=False,
        )
    if settings.app_env in LOCAL_LIKE_ENVS:
        logger.warning(
            "langgraph_checkpointer_memory_fallback app_env=%s reason=LANGGRAPH_DATABASE_URL_unset "
            "(IMP-14: MemorySaver local/test only; not production)",
            settings.app_env,
        )
        return build_memory_checkpointer()
    raise RuntimeError(
        "IMP-14: LANGGRAPH_DATABASE_URL required when APP_ENV is not local-like; "
        "refusing silent MemorySaver in staging/production"
    )


def resolve_worker_checkpointer(settings: Settings) -> object:
    """同步解析：无 DSN → Memory；有 DSN → 经粘滞 loop 装配 AsyncPostgresSaver。

    兼容测／旧调用方；生产有 DSN 时返回 AsyncSaver（须走 ainvoke）。
    """
    refuse_api_process(service_name=settings.service_name)
    dsn = (settings.langgraph_database_url or "").strip() or None
    if dsn:
        return run_on_worker_loop(resolve_worker_checkpointer_async(settings))
    if settings.app_env in LOCAL_LIKE_ENVS:
        logger.warning(
            "langgraph_checkpointer_memory_fallback app_env=%s reason=LANGGRAPH_DATABASE_URL_unset "
            "(IMP-14: MemorySaver local/test only; not production)",
            settings.app_env,
        )
        return build_memory_checkpointer()
    raise RuntimeError(
        "IMP-14: LANGGRAPH_DATABASE_URL required when APP_ENV is not local-like; "
        "refusing silent MemorySaver in staging/production"
    )


def resolve_worker_checkpointer_sync_compat(settings: Settings) -> object:
    """显式 sync ``PostgresSaver``（兼容／诊断）；**非**有 DSN 时的 worker 默认。"""
    refuse_api_process(service_name=settings.service_name)
    schema = (settings.langgraph_runtime_schema or DEFAULT_LANGGRAPH_SCHEMA).strip()
    dsn = (settings.langgraph_database_url or "").strip() or None
    if not dsn:
        raise ValueError("LANGGRAPH_DATABASE_URL required for sync compat checkpointer")
    return build_postgres_checkpointer(
        dsn,
        schema=schema,
        service_name=settings.service_name,
        run_setup=False,
    )


async def build_worker_teach_graph_async(
    settings: Settings | None = None,
) -> TeachGraphPort:
    """异步装配：有 DSN 时注入 AsyncPostgresSaver。"""
    cfg = settings or get_settings()
    refuse_api_process(service_name=cfg.service_name)
    checkpointer = await resolve_worker_checkpointer_async(cfg)
    agent = ClassroomTeachGraph(
        checkpointer=checkpointer,
        use_memory_checkpointer=False,
    )
    return SkeletonTeachGraphAdapter(agent=agent)


def build_worker_teach_graph(settings: Settings | None = None) -> TeachGraphPort:
    """编译 ``ClassroomTeachGraph`` 并包成 Port；供 drain 注入。

    有 DSN 时经粘滞 loop 装配 Async 路径（IMP-14 默认）。
    """
    cfg = settings or get_settings()
    refuse_api_process(service_name=cfg.service_name)
    dsn = (cfg.langgraph_database_url or "").strip() or None
    if dsn:
        return run_on_worker_loop(build_worker_teach_graph_async(cfg))
    checkpointer = resolve_worker_checkpointer(cfg)
    agent = ClassroomTeachGraph(
        checkpointer=checkpointer,
        use_memory_checkpointer=False,
    )
    return SkeletonTeachGraphAdapter(agent=agent)
