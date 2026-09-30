"""In-memory goal conversation admission and quota boundaries."""

from __future__ import annotations

import pytest

from app.core.errors import AppError
from app.core.goals import GoalStore, IdempotencyRecord, hash_request_body
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus


def test_conversation_turns_use_goal_policy_and_replay_without_double_counting() -> None:
    store = GoalStore()
    goal = GoalEntity(
        id="goal_conversation",
        owner_user_id="owner",
        raw_text="学习 Python",
        status=GoalStatus.draft,
        quota_policy={
            "clarification_warning_at": 2,
            "clarification_limit": 2,
            "outline_adjustment_limit": 1,
        },
    )
    store.put_with_idempotency(
        goal,
        IdempotencyRecord(
            owner_user_id="owner",
            key="initial",
            request_hash=hash_request_body({"raw_text": goal.raw_text}),
            route="create",
            goal_id=goal.id,
            response_status=201,
        ),
    )
    initial = store.get_creation_session(goal.id, "owner")
    assert initial is not None
    store.finish_conversation_run(initial["in_flight_run_id"], "owner", "请补充目标", None, False)

    request_hash = hash_request_body({"content": "完成一个脚本"})
    accepted = store.accept_conversation_turn(
        goal.id, "owner", "clarification", "完成一个脚本", "turns", "second", request_hash
    )
    replayed = store.accept_conversation_turn(
        goal.id, "owner", "clarification", "完成一个脚本", "turns", "second", request_hash
    )
    assert replayed == accepted
    assert accepted["clarification_count"] == 2
    reply = store.finish_conversation_run(accepted["run_id"], "owner", "可以开始", None, True)
    assert "剩余可交互次数：0" in reply["content"]

    with pytest.raises(AppError) as exhausted:
        store.accept_conversation_turn(
            goal.id, "owner", "clarification", "再问一次", "turns", "third", "third-hash"
        )
    assert exhausted.value.code == "CLARIFICATION_QUOTA_EXHAUSTED"

    with pytest.raises(AppError) as no_outline:
        store.accept_conversation_turn(
            goal.id, "owner", "outline_adjustment", "修改大纲", "turns", "adjust", "adjust-hash"
        )
    assert no_outline.value.code == "STATE_TRANSITION_DENIED"

    generated = store.accept_conversation_turn(
        goal.id, "owner", "generate_initial", "生成大纲", "syllabus", "generate", "generate-hash"
    )
    store.finish_conversation_run(
        generated["run_id"], "owner", "大纲已生成", None, True,
        draft_payload={
            "schema_version": "SyllabusDraftV1",
            "goal": "学习 Python",
            "title": "Python 入门",
            "version": 1,
            "nodes": [{
                "node_id": "draft_node",
                "order": 1,
                "title": "基础",
                "description": "学习基础知识",
                "suggested_learning_time": 30,
                "difficulty": "easy",
                "knowledge_points": [
                    {"name": "概念", "description": "理解概念"},
                    {"name": "示例", "description": "学习示例"},
                    {"name": "验证", "description": "验证结果"},
                ],
                "lesson_script": (
                    "本节学习基础知识，通过一个完整示例理解输入和输出，"
                    "再动手修改代码并验证结果，最后说明结果为什么正确。"
                ),
            }],
            "completion_project": "独立完成一个 Python 脚本，并说明输入、输出和验证步骤。",
        },
    )
    adjusted = store.accept_conversation_turn(
        goal.id, "owner", "outline_adjustment", "修改大纲", "turns", "adjust-2", "adjust-hash"
    )
    assert adjusted["adjustment_count"] == 1
    store.finish_conversation_run(adjusted["run_id"], "owner", "已修改", None, True)
    with pytest.raises(AppError) as adjustment_exhausted:
        store.accept_conversation_turn(
            goal.id,
            "owner",
            "outline_adjustment",
            "再次修改",
            "turns",
            "adjust-again",
            "another-hash",
        )
    assert adjustment_exhausted.value.code == "OUTLINE_ADJUSTMENT_QUOTA_EXHAUSTED"
