"""Application entry points for learning facts owned by this module."""

from __future__ import annotations

from app.application.curriculum_service import CurriculumService, get_curriculum_service
from app.application.goal_service import GoalService, get_goal_service
from app.application.profile_service import ProfileService, get_profile_service
from app.core.auth import Principal
from app.core.goals import GoalStore, get_goal_store
from app.core.profiles import ProfileRecord, get_profile_store
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus


class LearningService:
    def __init__(
        self,
        *,
        goal_service: GoalService | None = None,
        profile_service: ProfileService | None = None,
        curriculum_service: CurriculumService | None = None,
    ) -> None:
        self._goal_service = goal_service
        self._profile_service = profile_service
        self._curriculum_service = curriculum_service

    @property
    def goals(self) -> GoalService:
        return self._goal_service or get_goal_service()

    @property
    def profiles(self) -> ProfileService:
        return self._profile_service or get_profile_service()

    @property
    def curriculum(self) -> CurriculumService:
        return self._curriculum_service or get_curriculum_service()

    def get_goal(self, principal: Principal, goal_id: str) -> GoalEntity:
        return self.goals.get_goal(principal, goal_id)

    def current_classroom_node(
        self, *, owner_user_id: str, goal_id: str, curriculum_version: str
    ) -> dict[str, object]:
        goal = self.get_goal(Principal(user_id=owner_user_id, session_id="worker"), goal_id)
        document = goal.plan_json or {}
        draft = document.get("draft")
        nodes = draft.get("nodes") if isinstance(draft, dict) else None
        if (
            goal.status != GoalStatus.active
            or goal.course_version_id != curriculum_version
            or document.get("phase") != "locked"
            or document.get("locked") is not True
            or not isinstance(nodes, list)
        ):
            raise ValueError("Classroom curriculum is unavailable")
        for node in nodes:
            if (
                isinstance(node, dict)
                and node.get("node_id") == document.get("current_node_id")
                and isinstance(node.get("lesson_script"), str)
                and node["lesson_script"].strip()
            ):
                return {
                    "node_id": node["node_id"],
                    "title": node.get("title"),
                    "lesson_script": node["lesson_script"],
                }
        raise ValueError("Classroom current node is unavailable")

    def classroom_progress(self, goal: GoalEntity) -> dict[str, object] | None:
        if goal.status != GoalStatus.active or not goal.course_version_id:
            return None
        document = goal.plan_json or {}
        if document.get("phase") != "locked" or document.get("locked") is not True:
            return None
        if goal.course_version_id != f"personal:{goal.id}:{document.get('plan_version')}":
            return None
        draft = document.get("draft")
        if not isinstance(draft, dict):
            return None
        nodes = draft.get("nodes")
        if not isinstance(nodes, list) or not nodes:
            return None
        current_node_id = document.get("current_node_id")
        if not isinstance(current_node_id, str):
            return None
        for index, node in enumerate(nodes):
            if isinstance(node, dict) and node.get("node_id") == current_node_id:
                return {
                    "current_node_id": current_node_id,
                    "current_node_title": node.get("title"),
                    "phase": "TEACHING",
                    "completed_count": index,
                    "total_count": len(nodes),
                    "projection": "path_index_v1",
                }
        return None

    def list_goals_for_owner(self, owner_user_id: str) -> list[GoalEntity]:
        return get_goal_store().list_for_owner(owner_user_id)

    def get_profile_if_exists(self, user_id: str) -> ProfileRecord | None:
        return get_profile_store().get(user_id)

    def delete_for_user(self, user_id: str) -> None:
        get_goal_store().delete_for_user(user_id)
        get_profile_store().delete_for_user(user_id)


def get_learning_service(*, goal_store: GoalStore | None = None) -> LearningService:
    goal_service = GoalService(goal_store) if goal_store is not None else None
    return LearningService(goal_service=goal_service)
