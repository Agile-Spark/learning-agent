"""Adapt CurriculumStore versions to the T2.3 plan catalog shape."""

from __future__ import annotations

from app.domain.curriculum.models import CourseVersion as CurriculumCourseVersion
from app.domain.curriculum.status import CourseVersionStatus
from app.domain.plan.catalog_v0_mock import (
    CatalogNode,
)
from app.domain.plan.catalog_v0_mock import (
    CourseVersion as CatalogCourseVersion,
)
from app.domain.plan.catalog_v0_mock import (
    get_published_course as get_mock_published_course,
)


def curriculum_to_catalog(version: CurriculumCourseVersion) -> CatalogCourseVersion:
    """Map a curriculum CourseVersion onto the frozen catalog dataclass."""
    nodes = tuple(
        CatalogNode(
            node_id=n.id,
            order=n.order,
            title=n.title,
            prereqs=n.prereqs,
        )
        for n in version.nodes
    )
    return CatalogCourseVersion(
        course_version_id=version.id,
        slug=version.slug,
        title=version.title,
        theme=version.theme,
        semver=version.semver,
        status=version.status.value
        if isinstance(version.status, CourseVersionStatus)
        else str(version.status),
        nodes=nodes,
    )


def resolve_published_course(
    course_version_id: str,
    *,
    store: object | None = None,
) -> CatalogCourseVersion | None:
    """Prefer CurriculumStore published versions; fall back to ``catalog_v0_mock``.

    ``store`` accepts any object with ``get_published_version(id) -> CourseVersion | None``
    (typically ``CurriculumStore``). When omitted, the process singleton is used.
    """
    if store is None:
        from app.core.curriculum import get_curriculum_store

        store = get_curriculum_store()

    getter = getattr(store, "get_published_version", None)
    if callable(getter):
        stored = getter(course_version_id)
        if stored is not None and isinstance(stored, CurriculumCourseVersion):
            if stored.status == CourseVersionStatus.published:
                return curriculum_to_catalog(stored)

    return get_mock_published_course(course_version_id)
