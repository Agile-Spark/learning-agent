"""Classroom checkpointer 装配（IMP-13／IMP-14 · 关 R-IMP13-01）。

## 选型（诚实）

- **生产默认（有 DSN）**：``AsyncPostgresSaver`` + ``psycopg_pool.AsyncConnectionPool``。
  Worker 经粘滞 event loop + ``ainvoke`` 调用；**禁止**对 AsyncSaver 调 sync
  ``invoke`` 冒充绿。
- **兼容／local**：同步 ``PostgresSaver`` + ``ConnectionPool`` 仍保留（测／脚本）；
  **不得**作为有 DSN 时的 worker 默认。
- **Schema**：``langgraph_runtime``（经连接 ``search_path``；表名仍为官方
  ``checkpoints``／``checkpoint_blobs``／…）。与业务 journal **非同库原子**。
- **初始化**：``scripts/setup_langgraph_checkpointer.py``（默认 async ``setup()``）
  **一次性**建 schema＋表；**禁止**在每次用户请求／每次 ``build_*`` 内建表。

## P4-D1 serde／包版本（书面确认）

| 项 | 口径 |
| --- | --- |
| 包 | ``langgraph-checkpoint-postgres`` 钉 ``>=3.0.5,<4``（``uv.lock``）；
  与 ``langgraph==0.6.11`` 联测冒烟 |
| 序列化 | ``JsonPlusSerializer(pickle_fallback=False, allowed_json_modules=())``；
  **禁止** ``pickle_fallback=True``／``allowed_json_modules=True`` |
| 威胁面 | checkpoint 库须独立权限；不可信客户端不得直写 runtime 表后触发反序列化 |
| 未宣称 | ≠ 镇岳正式签字；≠ FZ-05／UAT／演练全绿 |

单测／Fake：``MemorySaver``（见 ``build_memory_checkpointer``）。
API 进程：**禁止**装配本模块生产 Postgres checkpointer（见 ``refuse_api_process``）。
"""

from __future__ import annotations

import logging
from typing import Any, cast
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

logger = logging.getLogger(__name__)

DEFAULT_LANGGRAPH_SCHEMA = "langgraph_runtime"

# 进程内持有 pool，避免 ``from_conn_string`` 上下文退出后连接关闭。
_pool_holders: list[Any] = []


def build_safe_checkpoint_serde() -> JsonPlusSerializer:
    """P4-D1：拒绝 pickle 回落与任意模块构造反序列化。"""
    return JsonPlusSerializer(pickle_fallback=False, allowed_json_modules=())


def build_memory_checkpointer() -> MemorySaver:
    """进程内内存 checkpointer（单测／本地 Fake）。"""
    return MemorySaver(serde=build_safe_checkpoint_serde())


def is_async_postgres_checkpointer(checkpointer: Any) -> bool:
    """是否为官方 ``AsyncPostgresSaver``（禁 sync invoke 假绿）。"""
    try:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    except ImportError:  # pragma: no cover
        return False
    return isinstance(checkpointer, AsyncPostgresSaver)


def to_psycopg_conninfo(url: str) -> str:
    """SQLAlchemy ``postgresql+psycopg://`` → psycopg ``postgresql://``。"""
    stripped = url.strip()
    if stripped.startswith("postgresql+psycopg://"):
        return "postgresql://" + stripped[len("postgresql+psycopg://") :]
    if stripped.startswith("postgres+psycopg://"):
        return "postgresql://" + stripped[len("postgres+psycopg://") :]
    if stripped.startswith("postgres://"):
        return "postgresql://" + stripped[len("postgres://") :]
    return stripped


def _with_search_path(conninfo: str, schema: str) -> str:
    """把 ``search_path`` 注入 DSN options（不覆盖既有 options）。"""
    parsed = urlparse(conninfo)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    option_bits = [p for p in query.get("options", "").split() if p]
    # 去掉已有 search_path，再钉死目标 schema
    option_bits = [p for p in option_bits if not p.startswith("-csearch_path")]
    option_bits.append(f"-csearch_path={schema},public")
    query["options"] = " ".join(option_bits)
    return urlunparse(parsed._replace(query=urlencode(query)))


def checkpoint_thread_id(*, owner_user_id: str, run_id: str) -> str:
    """主体命名空间：冻后对账／禁写均按 ``usr:<uid>:`` 前缀。"""
    uid = owner_user_id.strip()
    rid = run_id.strip()
    if not uid or not rid:
        raise ValueError("owner_user_id and run_id required for checkpoint thread_id")
    return f"usr:{uid}:run:{rid}"


def checkpoint_user_prefix(owner_user_id: str) -> str:
    return f"usr:{owner_user_id.strip()}:"


def assert_checkpoint_writes_allowed(owner_user_id: str) -> None:
    """checkpoint 写路径冻检（等价 ``assert_v2_writes_allowed(..., surface=checkpoint)``）。

    Agents 不得 import ``app.modules``；经 ``app.core.data_rights`` 复用同一门禁。
    """
    from app.core.data_rights import assert_user_writes_allowed

    assert_user_writes_allowed(owner_user_id, surface="checkpoint")


def refuse_api_process(*, service_name: str) -> None:
    """API 进程禁止持生产 checkpointer（L1／IMP-13c）。"""
    if service_name.strip().lower() == "api":
        raise RuntimeError(
            "IMP-13c: SERVICE_NAME=api must not assemble Postgres checkpointer; "
            "inject only in agent_worker"
        )


def setup_postgres_checkpointer(
    conn_string: str,
    *,
    schema: str = DEFAULT_LANGGRAPH_SCHEMA,
) -> None:
    """一次性迁移（sync）：CREATE SCHEMA + ``PostgresSaver.setup()``。

    兼容／local 脚本；生产默认见 ``setup_async_postgres_checkpointer``。
    **不得**挂到请求热路径。
    """
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg import Connection

    base = to_psycopg_conninfo(conn_string)
    with Connection.connect(base, autocommit=True) as conn:
        conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    scoped = _with_search_path(base, schema)
    with PostgresSaver.from_conn_string(scoped) as saver:
        saver.setup()
    logger.info(
        "langgraph_checkpointer_setup_ok mode=sync schema=%s (not request-path)",
        schema,
    )


async def setup_async_postgres_checkpointer(
    conn_string: str,
    *,
    schema: str = DEFAULT_LANGGRAPH_SCHEMA,
) -> None:
    """一次性迁移（async）：CREATE SCHEMA + ``AsyncPostgresSaver.setup()``。

    部署／本地 bootstrap 默认路径；**不得**挂到请求热路径。
    """
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg import AsyncConnection

    base = to_psycopg_conninfo(conn_string)
    async with await AsyncConnection.connect(base, autocommit=True) as conn:
        await conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    scoped = _with_search_path(base, schema)
    async with AsyncPostgresSaver.from_conn_string(
        scoped, serde=build_safe_checkpoint_serde()
    ) as saver:
        await saver.setup()
    logger.info(
        "langgraph_checkpointer_setup_ok mode=async schema=%s (not request-path)",
        schema,
    )


def build_postgres_checkpointer(
    conn_string: str | None = None,
    *,
    schema: str = DEFAULT_LANGGRAPH_SCHEMA,
    service_name: str | None = None,
    run_setup: bool = False,
) -> Any:
    """装配同步 ``PostgresSaver``（兼容／local；非 worker 有 DSN 默认）。

    Args:
        conn_string: 独立 DSN（可用 ``LANGGRAPH_DATABASE_URL``）；与业务库非同事务。
        schema: 默认 ``langgraph_runtime``。
        service_name: 传入时校验禁止 api 装配。
        run_setup: 仅运维脚本为 True；默认 False（禁止请求内建表）。

    Returns:
        ``PostgresSaver`` 实例（持有 pool；进程退出前勿丢引用）。
    """
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg import Connection
    from psycopg.rows import DictRow, dict_row
    from psycopg_pool import ConnectionPool

    if service_name is not None:
        refuse_api_process(service_name=service_name)
    if not conn_string or not str(conn_string).strip():
        raise ValueError("langgraph postgres DSN required for build_postgres_checkpointer")

    base = to_psycopg_conninfo(str(conn_string))
    if run_setup:
        setup_postgres_checkpointer(base, schema=schema)

    scoped = _with_search_path(base, schema)
    pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
        conninfo=scoped,
        max_size=10,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
        open=True,
    )
    _pool_holders.append(pool)
    saver = PostgresSaver(cast(Any, pool), serde=build_safe_checkpoint_serde())
    logger.info(
        "langgraph_postgres_checkpointer_ready mode=sync schema=%s setup_on_build=%s",
        schema,
        run_setup,
    )
    return saver


async def build_async_postgres_checkpointer(
    conn_string: str | None = None,
    *,
    schema: str = DEFAULT_LANGGRAPH_SCHEMA,
    service_name: str | None = None,
    run_setup: bool = False,
) -> Any:
    """装配生产 ``AsyncPostgresSaver``（长生命周期 ``AsyncConnectionPool``）。

    **须在 running event loop 内调用**（与后续 ``ainvoke`` 同一粘滞 loop）。

    Args:
        conn_string: 独立 DSN；与业务库非同事务。
        schema: 默认 ``langgraph_runtime``。
        service_name: 传入时校验禁止 api 装配。
        run_setup: 仅运维脚本为 True；默认 False（禁止请求内建表）。

    Returns:
        ``AsyncPostgresSaver`` 实例（持有 pool；进程退出前勿丢引用）。
    """
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg import AsyncConnection
    from psycopg.rows import DictRow, dict_row
    from psycopg_pool import AsyncConnectionPool

    if service_name is not None:
        refuse_api_process(service_name=service_name)
    if not conn_string or not str(conn_string).strip():
        raise ValueError(
            "langgraph postgres DSN required for build_async_postgres_checkpointer"
        )

    base = to_psycopg_conninfo(str(conn_string))
    if run_setup:
        await setup_async_postgres_checkpointer(base, schema=schema)

    scoped = _with_search_path(base, schema)
    pool: AsyncConnectionPool[AsyncConnection[DictRow]] = AsyncConnectionPool(
        conninfo=scoped,
        max_size=10,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
        open=False,
    )
    await pool.open()
    _pool_holders.append(pool)
    saver = AsyncPostgresSaver(cast(Any, pool), serde=build_safe_checkpoint_serde())
    logger.info(
        "langgraph_postgres_checkpointer_ready mode=async schema=%s setup_on_build=%s",
        schema,
        run_setup,
    )
    return saver


def list_thread_ids_for_user(checkpointer: Any, owner_user_id: str) -> list[str]:
    """对账夹具：列出某主体命名空间下已见 thread_id（sync ``list``）。"""
    if is_async_postgres_checkpointer(checkpointer):
        raise RuntimeError(
            "IMP-14: AsyncPostgresSaver requires alist_thread_ids_for_user; "
            "refuse sync list fake-green"
        )
    prefix = checkpoint_user_prefix(owner_user_id)
    seen: set[str] = set()
    for item in checkpointer.list(None):
        cfg = getattr(item, "config", None) or {}
        configurable = cfg.get("configurable") or {}
        tid = str(configurable.get("thread_id") or "")
        if tid.startswith(prefix):
            seen.add(tid)
    return sorted(seen)


async def alist_thread_ids_for_user(checkpointer: Any, owner_user_id: str) -> list[str]:
    """对账夹具（async）：``alist`` 列举主体命名空间 thread_id。"""
    prefix = checkpoint_user_prefix(owner_user_id)
    seen: set[str] = set()
    async for item in checkpointer.alist(None):
        cfg = getattr(item, "config", None) or {}
        configurable = cfg.get("configurable") or {}
        tid = str(configurable.get("thread_id") or "")
        if tid.startswith(prefix):
            seen.add(tid)
    return sorted(seen)


def assert_no_checkpoint_residue_when_frozen(
    checkpointer: Any,
    owner_user_id: str,
    *,
    allow_existing: bool = False,
) -> None:
    """业务已冻时：禁止将该主体 runtime 残留／新建当作合法恢复源。

    ``allow_existing=False``（默认）→ 任一残留 thread 即失败（演练／夹具严口径）。
    """
    from app.core.data_rights import get_data_rights_store
    from app.core.errors import AppError

    if not get_data_rights_store().is_deletion_in_progress(owner_user_id):
        return
    threads = list_thread_ids_for_user(checkpointer, owner_user_id)
    if threads and not allow_existing:
        raise AppError(
            code="CHECKPOINT_RESIDUE_WHILE_FROZEN",
            message="langgraph_runtime residue for frozen subject; not a recovery source",
            status_code=409,
            details={"thread_count": len(threads), "surface": "checkpoint"},
        )
