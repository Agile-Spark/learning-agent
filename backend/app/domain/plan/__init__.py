"""Plan domain — frozen mock catalog + rule engine (T2.3)."""

from app.domain.plan.catalog_v0_mock import (
    CATALOG_REF,
    CATALOG_VERSION,
    COURSES,
    DEFAULT_COURSE_VERSION_ID,
    map_tech_topic_to_course_version_id,
)

__all__ = [
    "CATALOG_REF",
    "CATALOG_VERSION",
    "COURSES",
    "DEFAULT_COURSE_VERSION_ID",
    "generate_plan_document",
    "map_tech_topic_to_course_version_id",
]


def __getattr__(name: str) -> object:
    if name == "generate_plan_document":
        from app.domain.plan.engine import generate_plan_document

        return generate_plan_document
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
