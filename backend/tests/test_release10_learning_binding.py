"""A confirmed personal plan is the source of classroom version and node."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CSRF_HEADER
from app.core.goals import get_goal_store, reset_goal_store_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus
from app.main import create_app
from tests.helpers.auth import login_as


@pytest.fixture()
def client() -> Iterator[TestClient]:
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_goal_store_for_tests()
    with TestClient(create_app()) as test_client:
        yield test_client


def test_confirmed_plan_pins_classroom_version_and_current_node(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_learning_binding")
    goal_id = f"goal_{uuid.uuid4().hex[:12]}"
    draft = {
        "schema_version": "SyllabusDraftV1",
        "title": "Python 入门",
        "nodes": [
            {
                "node_id": "node_1",
                "order": 1,
                "title": "变量",
                "lesson_script": (
                    "理解变量如何保存数据，并通过几个简单例子练习赋值和读取。"
                    "然后尝试修改变量，再观察程序输出如何随之变化。"
                ),
            },
            {
                "node_id": "node_2",
                "order": 2,
                "title": "循环",
                "lesson_script": (
                    "理解循环如何重复执行代码，并通过几个简单例子练习迭代。"
                    "然后对列表中的每个元素执行相同操作，观察结果。"
                ),
            },
        ],
        "completion_project": "编写一个读取数据、处理列表并输出统计结果的 Python 小程序。",
    }
    get_goal_store().put(
        GoalEntity(
            id=goal_id,
            owner_user_id="usr_learning_binding",
            raw_text="学习 Python",
            status=GoalStatus.awaiting_confirmation,
            plan_json={"flow": "mvp54", "phase": "draft", "plan_version": 3, "draft": draft},
        )
    )

    confirmed = client.post(
        f"/api/v2/goals/{goal_id}/plan/confirm",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={"plan_version": 3},
    )
    assert confirmed.status_code == 200, confirmed.text
    version = confirmed.json()["course_version_id"]
    assert version == f"personal:{goal_id}:3"

    goal = client.get(f"/api/v2/goals/{goal_id}")
    assert goal.status_code == 200, goal.text
    assert goal.json()["learning_progress"] == {
        "current_node_id": "node_1",
        "current_node_title": "变量",
        "phase": "TEACHING",
        "completed_count": 0,
        "total_count": 2,
        "projection": "path_index_v1",
    }

    wrong_version = client.post(
        "/api/v2/classroom/threads",
        headers={CSRF_HEADER: csrf},
        json={"goal_id": goal_id, "curriculum_version": "unconfirmed"},
    )
    assert wrong_version.status_code == 422

    created = client.post(
        "/api/v2/classroom/threads",
        headers={CSRF_HEADER: csrf},
        json={"goal_id": goal_id, "curriculum_version": version},
    )
    assert created.status_code == 201, created.text
    assert created.json()["curriculum_version"] == version

    other_csrf = login_as(client, user_id="usr_learning_other")
    hidden = client.post(
        "/api/v2/classroom/threads",
        headers={CSRF_HEADER: other_csrf},
        json={"goal_id": goal_id, "curriculum_version": version},
    )
    assert hidden.status_code == 404
