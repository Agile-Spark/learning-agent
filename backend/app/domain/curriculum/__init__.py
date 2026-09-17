"""Curriculum domain — course versions, import, plan catalog bridge (T3.1)."""

from app.domain.curriculum.import_package import import_course_file, parse_package
from app.domain.curriculum.models import (
    Course,
    CourseVersion,
    NodeObjectives,
    Rubric,
    SkillNode,
    SocraticScript,
)
from app.domain.curriculum.status import ContentStatus, CourseVersionStatus
from app.domain.curriculum.validation import (
    CurriculumValidationError,
    validate_course_version,
)

__all__ = [
    "ContentStatus",
    "Course",
    "CourseVersion",
    "CourseVersionStatus",
    "CurriculumValidationError",
    "NodeObjectives",
    "Rubric",
    "SkillNode",
    "SocraticScript",
    "curriculum_to_catalog",
    "import_course_file",
    "parse_package",
    "resolve_published_course",
    "validate_course_version",
]


def __getattr__(name: str) -> object:
    if name in {"curriculum_to_catalog", "resolve_published_course"}:
        from app.domain.curriculum import catalog_adapter

        return getattr(catalog_adapter, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
