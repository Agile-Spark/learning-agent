"""Curriculum application service (T3.1 read + import helpers)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.curriculum import CurriculumStore, get_curriculum_store
from app.domain.curriculum.import_package import import_course_file
from app.domain.curriculum.models import Course, CourseVersion


class CurriculumService:
    def __init__(self, store: CurriculumStore | None = None) -> None:
        self._store_override = store

    @property
    def _store(self) -> CurriculumStore:
        return (
            self._store_override
            if self._store_override is not None
            else get_curriculum_store()
        )

    def import_file(self, path: Path, *, publish: bool = True) -> CourseVersion:
        version = import_course_file(path, publish=publish)
        self._store.put_course(
            Course(
                id=version.course_id,
                slug=version.slug,
                title=version.title,
                theme=version.theme,
                completion_project=version.completion_project,
            )
        )
        return self._store.put_version(version)

    def list_published(self) -> list[CourseVersion]:
        return self._store.list_published_versions()

    def get_published(self, course_version_id: str) -> CourseVersion | None:
        return self._store.get_published_version(course_version_id)


def get_curriculum_service() -> CurriculumService:
    return CurriculumService()


def course_version_to_list_item(version: CourseVersion) -> dict[str, Any]:
    return {
        "id": version.id,
        "course_id": version.course_id,
        "slug": version.slug,
        "title": version.title,
        "theme": version.theme,
        "semver": version.semver,
        "status": version.status.value,
        "content_status": version.content_status.value,
        "completion_project": version.completion_project,
        "published_at": version.published_at,
        "node_count": len(version.nodes),
        "catalog_ref": version.catalog_ref,
    }


def course_version_to_detail(version: CourseVersion) -> dict[str, Any]:
    detail = version.to_dict(include_scripts=True)
    detail["node_count"] = len(version.nodes)
    return detail
