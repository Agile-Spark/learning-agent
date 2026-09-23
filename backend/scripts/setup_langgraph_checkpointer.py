#!/usr/bin/env python3
"""一次性初始化 ``langgraph_runtime`` checkpointer 表（IMP-13b／IMP-14c）。

用法（在 ``backend/`` 下）::

    uv run python scripts/setup_langgraph_checkpointer.py
    # 显式 sync（兼容）：
    uv run python scripts/setup_langgraph_checkpointer.py --sync

环境变量：
  - ``LANGGRAPH_DATABASE_URL``（优先）或 ``DATABASE_URL``
  - ``LANGGRAPH_RUNTIME_SCHEMA``（默认 ``langgraph_runtime``）

默认 **async** ``AsyncPostgresSaver.setup()``；**禁止**挂到 API／用户请求热路径。
与业务 Alembic 迁移**顺序**由云舟 runbook 钉死；本脚本不宣称双轨演练全绿。
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Setup langgraph_runtime checkpointer tables")
    parser.add_argument(
        "--sync",
        action="store_true",
        help="use sync PostgresSaver.setup (compat); default is async",
    )
    args = parser.parse_args(argv)

    url = (
        os.environ.get("LANGGRAPH_DATABASE_URL", "").strip()
        or os.environ.get("DATABASE_URL", "").strip()
    )
    if not url:
        print(
            "ERROR: set LANGGRAPH_DATABASE_URL (or DATABASE_URL) before setup",
            file=sys.stderr,
        )
        return 1
    schema = (
        os.environ.get("LANGGRAPH_RUNTIME_SCHEMA", "").strip() or "langgraph_runtime"
    )
    if args.sync:
        from app.agents.classroom.checkpointer import setup_postgres_checkpointer

        setup_postgres_checkpointer(url, schema=schema)
        print(f"OK: langgraph checkpointer ready mode=sync schema={schema}")
        return 0

    from app.agents.classroom.checkpointer import setup_async_postgres_checkpointer

    asyncio.run(setup_async_postgres_checkpointer(url, schema=schema))
    print(f"OK: langgraph checkpointer ready mode=async schema={schema}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
