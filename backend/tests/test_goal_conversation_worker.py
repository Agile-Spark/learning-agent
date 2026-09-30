"""Goal conversation worker commits Agent replies before session projection."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.adapters.llm.fake_model import FakeModelGateway
from app.contracts.model_outputs import SyllabusDraftV1
from app.core.goals import IdempotencyRecord, reset_goal_store_for_tests
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus
from app.workers.handlers.goal_conversation import drain_goal_conversation_runs


def test_worker_processes_initial_and_followup_runs_from_committed_messages() -> None:
    store = reset_goal_store_for_tests()
    goal = GoalEntity(
        id="goal_worker",
        owner_user_id="worker_owner",
        raw_text="学习 SQL",
        status=GoalStatus.diagnosing,
        quota_policy={
            "clarification_warning_at": 2,
            "clarification_limit": 2,
            "outline_adjustment_limit": 1,
        },
    )
    store.put_with_idempotency(
        goal,
        IdempotencyRecord(
            owner_user_id="worker_owner",
            key="create-worker",
            request_hash="create-hash",
            route="POST /goals",
            goal_id=goal.id,
            response_status=201,
        ),
    )

    assert drain_goal_conversation_runs(gateway=FakeModelGateway()) == 1
    initial = store.get_creation_session(goal.id, "worker_owner")
    assert initial is not None
    assert initial["in_flight_run_id"] is None
    assert initial["agent_phase"] == "ready_to_generate"
    assert initial["turns"][-1]["role"] == "assistant"

    accepted = store.accept_conversation_turn(
        goal.id,
        "worker_owner",
        "clarification",
        "完成一组 SQL 查询",
        "turns",
        "followup",
        "followup-hash",
    )
    assert drain_goal_conversation_runs(gateway=FakeModelGateway()) == 1
    resumed = store.get_creation_session(goal.id, "worker_owner")
    assert resumed is not None
    assert resumed["clarification_count"] == 2
    assert resumed["in_flight_run_id"] is None
    assert resumed["turns"][-1]["request_id"] == accepted["run_id"]
    assert "剩余可交互次数：0" in resumed["turns"][-1]["content"]


def test_worker_adjustment_saves_new_immutable_outline_version() -> None:
    store = reset_goal_store_for_tests()
    draft: dict[str, Any] = {
        "schema_version": "SyllabusDraftV1",
        "goal": "学习 SQL",
        "title": "SQL 入门",
        "version": 1,
        "nodes": [
            {
                "node_id": "node_original",
                "order": 1,
                "title": "查询基础",
                "description": "学习基础查询",
                "suggested_learning_time": 30,
                "difficulty": "easy",
                "knowledge_points": [
                    {"name": "表", "description": "理解表"},
                    {"name": "列", "description": "理解列"},
                    {"name": "查询", "description": "编写查询"},
                ],
                "lesson_script": (
                    "本节通过示例认识表和列，再编写查询语句并核对输出是否符合预期。"
                    "接着修改查询条件，观察结果变化，最后说明如何检查每个查询的正确性。"
                ),
            }
        ],
        "completion_project": "编写一组 SQL 查询并逐条说明输入、输出和验证方法。",
    }
    SyllabusDraftV1.model_validate(draft)
    original = deepcopy(draft)
    goal = GoalEntity(
        id="goal_adjust",
        owner_user_id="worker_owner",
        raw_text="学习 SQL",
        status=GoalStatus.awaiting_confirmation,
        quota_policy={
            "clarification_warning_at": 2,
            "clarification_limit": 3,
            "outline_adjustment_limit": 1,
        },
        plan_json={"flow": "mvp54", "draft": draft, "plan_version": 1},
    )
    store.put_with_idempotency(
        goal,
        IdempotencyRecord(
            owner_user_id="worker_owner",
            key="create-adjust",
            request_hash="create-hash",
            route="POST /goals",
            goal_id=goal.id,
            response_status=201,
        ),
    )
    assert drain_goal_conversation_runs(gateway=FakeModelGateway()) == 1
    store.accept_conversation_turn(
        goal.id, "worker_owner", "outline_adjustment", "请改标题", "turns", "adjust", "hash"
    )
    assert drain_goal_conversation_runs(gateway=FakeModelGateway()) == 1
    current = store.get(goal.id)
    assert current is not None
    assert current.current_draft_version == 2
    assert store.get_syllabus_version(goal.id, "worker_owner", 1) == original
    updated = store.get_syllabus_version(goal.id, "worker_owner", 2)
    assert updated is not None
    assert updated["title"] == "改后的课纲"
    assert updated["nodes"][0]["node_id"] != original["nodes"][0]["node_id"]


def test_first_generation_is_free_and_regeneration_uses_adjustment_quota() -> None:
    store = reset_goal_store_for_tests()
    goal = GoalEntity(
        id="goal_generate",
        owner_user_id="worker_owner",
        raw_text="学习 Python 数据分析",
        status=GoalStatus.diagnosing,
        quota_policy={
            "clarification_warning_at": 2,
            "clarification_limit": 3,
            "outline_adjustment_limit": 1,
        },
    )
    store.put_with_idempotency(
        goal,
        IdempotencyRecord(
            owner_user_id="worker_owner",
            key="create-generate",
            request_hash="create-hash",
            route="POST /goals",
            goal_id=goal.id,
            response_status=201,
        ),
    )
    assert drain_goal_conversation_runs(gateway=FakeModelGateway()) == 1
    first = store.accept_conversation_turn(
        goal.id, "worker_owner", "generate_initial", "生成大纲",
        "syllabus", "generate", "generate-hash",
    )
    assert first["adjustment_count"] == 0
    assert drain_goal_conversation_runs(gateway=FakeModelGateway()) == 1
    generated = store.get_creation_session(goal.id, "worker_owner")
    assert generated is not None
    assert generated["agent_phase"] == "outline_ready"
    assert store.get_syllabus_version(goal.id, "worker_owner", 1) is not None

    regenerated = store.accept_conversation_turn(
        goal.id, "worker_owner", "regenerate", "重新生成大纲",
        "syllabus", "regenerate", "regenerate-hash",
    )
    assert regenerated["adjustment_count"] == 1
    assert drain_goal_conversation_runs(gateway=FakeModelGateway()) == 1
    current = store.get(goal.id)
    assert current is not None and current.current_draft_version == 2
    assert store.get_syllabus_version(goal.id, "worker_owner", 1) is not None
