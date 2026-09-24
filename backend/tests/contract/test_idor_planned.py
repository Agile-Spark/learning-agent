"""IDOR / 越权语义计划用例（T1+）；文档化但不阻塞 T0.2。"""

from __future__ import annotations

import pytest

# Plan IDs for Mingjing + Zhenyue alignment (02 §3.2 / §6.7).
IDOR_CASES = [
    pytest.param(
        "IDOR-01",
        "GET /api/v2/goals/{goal_id} 跨用户 goal → 404 NOT_FOUND（不泄露存在性）",
        id="IDOR-01-goal",
    ),
    pytest.param(
        "IDOR-02",
        "GET /api/v2/classroom/threads/{thread_id} 跨用户 thread → 404",
        id="IDOR-02-thread",
    ),
    pytest.param(
        "IDOR-03",
        "GET /api/v2/classroom/threads/{thread_id}/events SSE 跨用户订阅拒绝",
        id="IDOR-03-sse",
    ),
    pytest.param(
        "IDOR-04",
        "GET /api/v2/me/data-rights/requests/{id}/download 跨用户导出 object key → 拒绝",
        id="IDOR-04-export",
    ),
]


@pytest.mark.skip(reason="T1+：鉴权与资源归属落地后再启用 IDOR 契约/集成用例")
@pytest.mark.parametrize(("case_id", "description"), IDOR_CASES)
def test_idor_plan_documented(case_id: str, description: str) -> None:
    """占位：列出越权用例 ID，供 T1+ 启用以免遗忘。"""
    raise AssertionError(f"should remain skipped until T1+: {case_id} {description}")
