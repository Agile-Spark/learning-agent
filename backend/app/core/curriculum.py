"""In-memory curriculum store (T3.1; Postgres later).

Not durable across process restarts — same lifecycle as GoalStore / ProfileStore.
**Not multi-instance safe**: each API/worker process holds its own map. Import via
CLI only affects the process that runs the CLI unless callers share the store
(tests use ``reset_curriculum_store_for_tests`` / ``put``).

Only ``published`` versions are returned by read helpers used by plan + GET APIs.
"""

from __future__ import annotations

import threading

from app.domain.curriculum.models import Course, CourseVersion, copy_course_version
from app.domain.curriculum.status import CourseVersionStatus


class CurriculumStore:
    """Process-local course / course_version registry until Curriculum DB lands."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._courses: dict[str, Course] = {}
        self._versions: dict[str, CourseVersion] = {}

    def put_course(self, course: Course) -> Course:
        with self._lock:
            stored = Course(
                id=course.id,
                slug=course.slug,
                title=course.title,
                theme=course.theme,
                completion_project=course.completion_project,
            )
            self._courses[course.id] = stored
            return Course(
                id=stored.id,
                slug=stored.slug,
                title=stored.title,
                theme=stored.theme,
                completion_project=stored.completion_project,
            )

    def put_version(self, version: CourseVersion) -> CourseVersion:
        with self._lock:
            stored = copy_course_version(version)
            self._versions[version.id] = stored
            return copy_course_version(stored)

    def get_version(self, course_version_id: str) -> CourseVersion | None:
        with self._lock:
            version = self._versions.get(course_version_id)
            if version is None:
                return None
            return copy_course_version(version)

    def get_published_version(self, course_version_id: str) -> CourseVersion | None:
        version = self.get_version(course_version_id)
        if version is None:
            return None
        if version.status != CourseVersionStatus.published:
            return None
        return version

    def list_published_versions(self) -> list[CourseVersion]:
        with self._lock:
            items = [
                copy_course_version(v)
                for v in self._versions.values()
                if v.status == CourseVersionStatus.published
            ]
        items.sort(key=lambda v: (v.theme, v.id))
        return items

    def clear(self) -> None:
        with self._lock:
            self._courses.clear()
            self._versions.clear()


_curriculum_store = CurriculumStore()


def get_curriculum_store() -> CurriculumStore:
    return _curriculum_store


def reset_curriculum_store_for_tests() -> CurriculumStore:
    _curriculum_store.clear()
    return _curriculum_store
