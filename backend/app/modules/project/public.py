"""Application entry points for project facts owned by this module."""

from app.application.project_service import ProjectService, get_project_service
from app.core.project import get_project_store
from app.domain.project.models import GoalProjectRecord, ProjectStageRecord


class ProjectDataService:
    def get_project_for_goal(self, goal_id: str) -> GoalProjectRecord | None:
        return get_project_store().get_project_by_goal(goal_id)

    def list_stages_for_goal(self, goal_id: str) -> list[ProjectStageRecord]:
        return get_project_store().list_stages_for_goal(goal_id)

    def delete_for_user(self, user_id: str) -> None:
        get_project_store().delete_for_user(user_id)


def get_project_data_service() -> ProjectDataService:
    return ProjectDataService()


__all__ = [
    "ProjectDataService",
    "ProjectService",
    "get_project_data_service",
    "get_project_service",
]
