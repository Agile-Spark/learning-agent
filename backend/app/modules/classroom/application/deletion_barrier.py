"""Classroom v2 删除写屏障（IMP-8b · H1／L4-4）。

权威写前调用；复用 ``assert_user_writes_allowed``。
禁止 F6-HANG／挂起钩子进入本模块（R-OPS-09）。
"""

from __future__ import annotations

from typing import Literal

from app.core.data_rights import assert_user_writes_allowed

WriteSurface = Literal["business", "journal", "draft", "checkpoint", "run"]


def assert_v2_writes_allowed(
    user_id: str,
    *,
    surface: WriteSurface = "journal",
) -> None:
    """冻检：删除进行中 → ``DELETION_IN_PROGRESS``（409）。"""
    assert_user_writes_allowed(user_id, surface=surface)
