"""agent_worker 粘滞 event loop（IMP-14 最小可证路径）。

``AsyncPostgresSaver`` 在 ``__init__`` 内捕获 ``asyncio.get_running_loop()``；
若每次 ``asyncio.run`` 新建／关闭 loop，第二轮调用会指向已关闭 loop。

本模块提供进程内长生命周期 loop，供 drain／Port ``ainvoke`` 复用。
**债**：worker 主循环仍为同步 poll；未全量 async 化（见 HANDOFF）。
"""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import TypeVar

_T = TypeVar("_T")

_worker_loop: asyncio.AbstractEventLoop | None = None


def get_worker_loop() -> asyncio.AbstractEventLoop:
    """返回（或创建）worker 粘滞 loop；不得在已有 running loop 内调用。"""
    global _worker_loop
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    if running is not None:
        raise RuntimeError(
            "IMP-14: get_worker_loop must not be called from inside a running event loop"
        )
    if _worker_loop is None or _worker_loop.is_closed():
        _worker_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_worker_loop)
    return _worker_loop


def run_on_worker_loop(coro: Coroutine[object, object, _T]) -> _T:
    """在粘滞 loop 上 ``run_until_complete``（sync drain → async 图）。"""
    loop = get_worker_loop()
    return loop.run_until_complete(coro)


def reset_worker_loop_for_tests() -> None:
    """单测夹具：关闭并丢弃粘滞 loop。"""
    global _worker_loop
    if _worker_loop is not None and not _worker_loop.is_closed():
        _worker_loop.close()
    _worker_loop = None
