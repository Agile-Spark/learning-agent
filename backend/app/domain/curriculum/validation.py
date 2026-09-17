"""Curriculum package validation (DAG, scripts, rubrics)."""

from __future__ import annotations

from collections.abc import Mapping

from app.domain.curriculum.models import CourseVersion, SkillNode


class CurriculumValidationError(ValueError):
    """Raised when an import package fails structural checks."""


def validate_course_version(version: CourseVersion) -> None:
    """Validate DAG integrity and script/rubric completeness.

    Raises:
        CurriculumValidationError: on cycle, missing prereq, or missing script/rubric.
    """
    if not version.nodes:
        raise CurriculumValidationError("course version must contain at least one node")

    node_ids = [n.id for n in version.nodes]
    if len(node_ids) != len(set(node_ids)):
        raise CurriculumValidationError("duplicate skill node ids")

    by_id = {n.id: n for n in version.nodes}

    for node in version.nodes:
        for pre in node.prereqs:
            if pre not in by_id:
                raise CurriculumValidationError(
                    f"node {node.id} references unknown prereq {pre}"
                )
        if not node.script_id or node.script_id not in version.scripts:
            raise CurriculumValidationError(
                f"node {node.id} missing script (script_id={node.script_id!r})"
            )
        if not node.rubric_id or node.rubric_id not in version.rubrics:
            raise CurriculumValidationError(
                f"node {node.id} missing rubric (rubric_id={node.rubric_id!r})"
            )

    _assert_acyclic(by_id)


def _assert_acyclic(by_id: Mapping[str, SkillNode]) -> None:
    """DFS cycle detection over prereqs adjacency."""
    depth_cache: dict[str, int] = {}

    def depth(node_id: str, stack: set[str]) -> int:
        if node_id in depth_cache:
            return depth_cache[node_id]
        if node_id in stack:
            raise CurriculumValidationError(f"cycle detected at {node_id}")
        node = by_id[node_id]
        stack.add(node_id)
        d = 0
        for pre in node.prereqs:
            d = max(d, depth(pre, stack) + 1)
        stack.remove(node_id)
        depth_cache[node_id] = d
        return d

    for node_id in by_id:
        depth(node_id, set())
