from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.llm.fake_model import FakeModelGateway
from app.agents.classroom.graph import ClassroomTeachGraph
from app.application.goal_service import GoalService
from app.contracts.model_outputs import TeachingReplyV1
from app.core.config import Settings
from app.core.errors import AppError
from app.core.goals import GoalStore
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus
from app.entrypoints.agent_worker import teach_graph as worker_graph
from app.modules.classroom.ports.teach_graph import TeachGraphRequest
from app.modules.learning.public import LearningService
from app.runtime.contracts import ExecutionGrant


class _Learning:
    def current_classroom_node(self, **_: str) -> dict[str, object]:
        return {
            "node_id": "node_1",
            "title": "HTTP 请求",
            "lesson_script": "使用 requests.get 发送 GET 请求。",
        }


def test_current_classroom_node_checks_owner_and_version() -> None:
    store = GoalStore()
    store.put(
        GoalEntity(
            id="goal_1",
            owner_user_id="user_1",
            raw_text="学习 HTTP",
            status=GoalStatus.active,
            course_version_id="personal:goal_1:1",
            plan_json={
                "phase": "locked",
                "locked": True,
                "current_node_id": "node_1",
                "draft": {
                    "nodes": [
                        {
                            "node_id": "node_1",
                            "title": "HTTP 请求",
                            "lesson_script": "学习 GET 请求。",
                        }
                    ]
                },
            },
        )
    )
    service = LearningService(goal_service=GoalService(store))
    assert service.current_classroom_node(
        owner_user_id="user_1",
        goal_id="goal_1",
        curriculum_version="personal:goal_1:1",
    )["lesson_script"] == "学习 GET 请求。"
    with pytest.raises(AppError):
        service.current_classroom_node(
            owner_user_id="other_user",
            goal_id="goal_1",
            curriculum_version="personal:goal_1:1",
        )
    with pytest.raises(ValueError, match="unavailable"):
        service.current_classroom_node(
            owner_user_id="user_1",
            goal_id="goal_1",
            curriculum_version="personal:goal_1:2",
        )


def _request() -> TeachGraphRequest:
    return TeachGraphRequest(
        grant=ExecutionGrant(
            run_id="run_reply",
            attempt_no=1,
            fencing_token=1,
            worker_id="worker",
            lease_until=datetime.now(UTC) + timedelta(seconds=60),
        ),
        run_id="run_reply",
        thread_id="thread_reply",
        attempt_no=1,
        fencing_token=1,
        task_semantics="general_tutor",
        fixed_input={
            "run_id": "run_reply",
            "task_semantics": "general_tutor",
            "input": {"text": "GET 是什么？"},
            "owner_user_id": "user_1",
            "goal_id": "goal_1",
            "curriculum_version": "personal:goal_1:1",
        },
    )


def test_worker_commits_validated_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker_graph, "get_learning_service", lambda: _Learning())
    monkeypatch.setattr(worker_graph, "get_model_gateway", lambda: object())

    def model_reply(**kwargs: object) -> TeachingReplyV1:
        context = kwargs["context"]
        assert isinstance(context, dict)
        assert context["untrusted_user"] == {"message": "GET 是什么？"}
        assert context["trusted"]["current_node"]["node_id"] == "node_1"
        return TeachingReplyV1(
            assistant_message="GET 用于从服务器获取资源。",
            content_format="text/plain",
            grounded_node_id="node_1",
            committed_intensity="explain",
            committed_dial=0.0,
            committed_proposed_transition=None,
        )

    monkeypatch.setattr(worker_graph, "call_json_role", model_reply)
    adapter = worker_graph.WorkerTeachGraphAdapter(
        agent=ClassroomTeachGraph(use_memory_checkpointer=False)
    )
    result = asyncio.run(adapter.ainvoke(_request()))

    assert result.terminal_status == "succeeded"
    assert result.message == "GET 用于从服务器获取资源。"
    assert result.extras["committed_parts"] == [
        {"kind": "text", "text": result.message}
    ]


def test_worker_rejects_reply_for_other_node(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker_graph, "get_learning_service", lambda: _Learning())
    monkeypatch.setattr(worker_graph, "get_model_gateway", lambda: object())
    monkeypatch.setattr(
        worker_graph,
        "call_json_role",
        lambda **_: TeachingReplyV1(
            assistant_message="无关回复",
            content_format="text/plain",
            grounded_node_id="other_node",
            committed_intensity="explain",
            committed_dial=0.0,
        ),
    )
    adapter = worker_graph.WorkerTeachGraphAdapter(
        agent=ClassroomTeachGraph(use_memory_checkpointer=False)
    )
    with pytest.raises(AppError, match="grounding validation"):
        asyncio.run(adapter.ainvoke(_request()))


def test_worker_fake_gateway_produces_visible_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker_graph, "get_learning_service", lambda: _Learning())
    monkeypatch.setattr(worker_graph, "get_model_gateway", FakeModelGateway)
    monkeypatch.setattr(
        worker_graph,
        "get_settings",
        lambda: Settings(app_env="test", model_gateway_mode="fake"),
    )
    adapter = worker_graph.WorkerTeachGraphAdapter(
        agent=ClassroomTeachGraph(use_memory_checkpointer=False)
    )
    result = asyncio.run(adapter.ainvoke(_request()))
    assert result.terminal_status == "succeeded"
    assert result.message is not None
    assert "GET 是什么" in result.message
    assert "requests.get" in result.message
