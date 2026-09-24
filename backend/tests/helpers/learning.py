"""Confirmed Learning facts for Classroom route tests."""

from app.core.goals import get_goal_store
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus


def seed_confirmed_goal(*, goal_id: str, owner_user_id: str, version: str) -> None:
    get_goal_store().put(
        GoalEntity(
            id=goal_id,
            owner_user_id=owner_user_id,
            raw_text="Learn Python",
            status=GoalStatus.active,
            course_version_id=version,
            plan_json={
                "flow": "mvp54",
                "phase": "locked",
                "locked": True,
                "plan_version": 1,
                "current_node_id": "node_1",
                "draft": {
                    "nodes": [{"node_id": "node_1", "title": "Variables"}],
                },
            },
        )
    )
