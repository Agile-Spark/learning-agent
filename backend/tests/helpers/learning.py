"""Confirmed Learning facts for Classroom route tests."""

from app.core.goals import get_goal_store
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalPhase, GoalStatus


def seed_confirmed_goal(*, goal_id: str, owner_user_id: str, version: str) -> None:
    get_goal_store().put(
        GoalEntity(
            id=goal_id,
            owner_user_id=owner_user_id,
            raw_text="Learn Python",
            status=GoalStatus.active,
            goal_phase=GoalPhase.confirmed,
            course_version_id=version,
            confirmed_version=1,
            plan_json={
                "flow": "mvp54",
                "phase": "locked",
                "locked": True,
                "plan_version": 1,
                "current_node_id": "node_1",
                "draft": {
                    "schema_version": "SyllabusDraftV1",
                    "goal": "Learn Python",
                    "title": "Python basics",
                    "version": 1,
                    "nodes": [{
                        "node_id": "node_1",
                        "order": 1,
                        "title": "Variables",
                        "description": "Learn to use variables",
                        "suggested_learning_time": 30,
                        "difficulty": "easy",
                        "knowledge_points": [
                            {"name": "Names", "description": "Name values"},
                            {"name": "Types", "description": "Recognize value types"},
                            {"name": "Assignment", "description": "Assign values"},
                        ],
                        "lesson_script": (
                            "Introduce variables and value types, then assign values in short "
                            "examples. Change each assignment and explain the resulting output."
                        ),
                    }],
                    "completion_project": (
                        "Create a small Python program using variables, submit its output, "
                        "and explain how each assignment changes the result."
                    ),
                },
            },
        )
    )
