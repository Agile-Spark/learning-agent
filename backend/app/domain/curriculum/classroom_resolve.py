"""Resolve published curriculum packages with scripts for classroom (T4.1)."""

from __future__ import annotations

from pathlib import Path

from app.core.curriculum import CurriculumStore, get_curriculum_store
from app.domain.curriculum.import_package import import_course_file
from app.domain.curriculum.models import CourseVersion
from app.domain.curriculum.status import CourseVersionStatus

# backend/content/courses relative to this file: domain/curriculum → ../../../content
_CONTENT_COURSES = (
    Path(__file__).resolve().parents[3] / "content" / "courses"
)

# version.id → package filename (frozen mock alignment).
_VERSION_FILE_MAP: dict[str, str] = {
    "cv_mock_c1_llm_v0": "c1_llm_v0.yaml",
    "cv_mock_c2_rag_v0": "c2_rag_v0.yaml",
    "cv_mock_c3_agent_v0": "c3_agent_v0.yaml",
}


def resolve_published_curriculum_version(
    course_version_id: str,
    *,
    store: CurriculumStore | None = None,
) -> CourseVersion | None:
    """Prefer CurriculumStore; fall back to content/courses YAML (published).

    Does not mutate the store on fallback (read-only load for classroom).
    """
    curriculum = store or get_curriculum_store()
    stored = curriculum.get_published_version(course_version_id)
    if stored is not None:
        return stored

    filename = _VERSION_FILE_MAP.get(course_version_id)
    if filename is None:
        return None
    path = _CONTENT_COURSES / filename
    if not path.is_file():
        return None
    version = import_course_file(path, publish=True)
    if version.id != course_version_id:
        return None
    if version.status != CourseVersionStatus.published:
        return None
    return version


def select_first_node_id(
    version: CourseVersion,
    *,
    plan_json: dict[str, object] | None,
) -> str:
    """Prefer plan_json.path.nodes[0]; else DAG ``order`` minimum (Q8)."""
    if plan_json is not None:
        path = plan_json.get("path")
        if isinstance(path, dict):
            nodes = path.get("nodes")
            if isinstance(nodes, list) and nodes:
                first = nodes[0]
                if isinstance(first, dict) and first.get("node_id"):
                    return str(first["node_id"])
    if not version.nodes:
        raise ValueError("course version has no nodes")
    ordered = sorted(version.nodes, key=lambda n: n.order)
    return ordered[0].id
