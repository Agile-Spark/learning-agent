"""Parse and validate curriculum import packages (YAML or JSON)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from app.domain.curriculum.models import (
    Course,
    CourseVersion,
    NodeObjectives,
    Rubric,
    SkillNode,
    SocraticScript,
    utc_now,
)
from app.domain.curriculum.status import ContentStatus, CourseVersionStatus
from app.domain.curriculum.validation import (
    CurriculumValidationError,
    validate_course_version,
)

SUPPORTED_SCHEMA_VERSIONS = frozenset({1})


def load_package_file(path: Path) -> dict[str, Any]:
    """Load a YAML or JSON curriculum package from disk."""
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix in {".yaml", ".yml"}:
        data = yaml.safe_load(text)
    elif suffix == ".json":
        data = json.loads(text)
    else:
        # Try YAML first, then JSON.
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError:
            data = json.loads(text)
    if not isinstance(data, dict):
        raise CurriculumValidationError("package root must be a mapping")
    return data


def parse_package(data: dict[str, Any], *, publish: bool = True) -> CourseVersion:
    """Build a CourseVersion from package dict; validate; optionally publish."""
    schema_version = int(data.get("schema_version") or 0)
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise CurriculumValidationError(
            f"unsupported schema_version={schema_version}; "
            f"supported={sorted(SUPPORTED_SCHEMA_VERSIONS)}"
        )

    course_raw = data.get("course")
    version_raw = data.get("version")
    nodes_raw = data.get("nodes")
    if not isinstance(course_raw, dict):
        raise CurriculumValidationError("package.course must be an object")
    if not isinstance(version_raw, dict):
        raise CurriculumValidationError("package.version must be an object")
    if not isinstance(nodes_raw, list) or not nodes_raw:
        raise CurriculumValidationError("package.nodes must be a non-empty list")

    course = Course(
        id=_require_str(course_raw, "id", path="course.id"),
        slug=_require_str(course_raw, "slug", path="course.slug"),
        title=_require_str(course_raw, "title", path="course.title"),
        theme=_require_str(course_raw, "theme", path="course.theme"),
        completion_project=str(course_raw.get("completion_project") or ""),
    )

    version_id = _require_str(version_raw, "id", path="version.id")
    content_status = ContentStatus(
        str(version_raw.get("content_status") or ContentStatus.skeleton.value)
    )
    completion = str(
        version_raw.get("completion_project") or course.completion_project or ""
    )

    scripts: dict[str, SocraticScript] = {}
    rubrics: dict[str, Rubric] = {}
    nodes: list[SkillNode] = []

    for idx, node_raw in enumerate(nodes_raw):
        if not isinstance(node_raw, dict):
            raise CurriculumValidationError(f"nodes[{idx}] must be an object")
        node_id = _require_str(node_raw, "id", path=f"nodes[{idx}].id")
        script_raw = node_raw.get("script")
        rubric_raw = node_raw.get("rubric")
        if not isinstance(script_raw, dict):
            raise CurriculumValidationError(f"nodes[{idx}].script is required")
        if not isinstance(rubric_raw, dict):
            raise CurriculumValidationError(f"nodes[{idx}].rubric is required")

        script = _parse_script(script_raw, path=f"nodes[{idx}].script")
        rubric = _parse_rubric(rubric_raw, path=f"nodes[{idx}].rubric")
        if script.id in scripts and scripts[script.id] != script:
            raise CurriculumValidationError(f"conflicting script id {script.id}")
        if rubric.id in rubrics and rubrics[rubric.id] != rubric:
            raise CurriculumValidationError(f"conflicting rubric id {rubric.id}")
        scripts[script.id] = script
        rubrics[rubric.id] = rubric

        objectives_raw = node_raw.get("objectives") or {}
        if not isinstance(objectives_raw, dict):
            raise CurriculumValidationError(f"nodes[{idx}].objectives must be an object")
        chain = objectives_raw.get("question_chain") or ["（stub）继续追问"]
        if not isinstance(chain, list):
            raise CurriculumValidationError(
                f"nodes[{idx}].objectives.question_chain must be a list"
            )
        objectives = NodeObjectives(
            prerequisites=str(objectives_raw.get("prerequisites") or "（stub）无额外前置"),
            question_chain=tuple(str(x) for x in chain),
            practice=str(objectives_raw.get("practice") or "（stub）完成最小练习"),
            transfer=str(objectives_raw.get("transfer") or "（stub）迁移到相近任务"),
        )

        prereqs_raw = node_raw.get("prereqs") or []
        if not isinstance(prereqs_raw, list):
            raise CurriculumValidationError(f"nodes[{idx}].prereqs must be a list")

        node_content = ContentStatus(
            str(node_raw.get("content_status") or content_status.value)
        )
        nodes.append(
            SkillNode(
                id=node_id,
                course_version_id=version_id,
                title=_require_str(node_raw, "title", path=f"nodes[{idx}].title"),
                order=int(node_raw.get("order") or idx + 1),
                prereqs=tuple(str(p) for p in prereqs_raw),
                difficulty=str(node_raw.get("difficulty") or "beginner"),
                bloom_target=str(node_raw.get("bloom_target") or "apply"),
                script_id=script.id,
                rubric_id=rubric.id,
                objectives=objectives,
                content_status=node_content,
            )
        )

    status = CourseVersionStatus.draft
    published_at = None
    if publish:
        status = CourseVersionStatus.published
        published_at = utc_now()

    version = CourseVersion(
        id=version_id,
        course_id=course.id,
        slug=str(version_raw.get("slug") or course.slug),
        title=str(version_raw.get("title") or course.title),
        theme=str(version_raw.get("theme") or course.theme),
        semver=_require_str(version_raw, "semver", path="version.semver"),
        status=status,
        nodes=tuple(nodes),
        scripts=scripts,
        rubrics=rubrics,
        content_status=content_status,
        completion_project=completion,
        published_at=published_at,
        catalog_ref=str(data.get("catalog_ref") or "course_catalog_v0_mock"),
    )
    validate_course_version(version)
    return version


def import_course_file(path: Path, *, publish: bool = True) -> CourseVersion:
    """Load, parse, validate, and return a course version from a package file."""
    return parse_package(load_package_file(path), publish=publish)


def _require_str(raw: dict[str, Any], key: str, *, path: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CurriculumValidationError(f"{path} is required")
    return value.strip()


def _parse_script(raw: dict[str, Any], *, path: str) -> SocraticScript:
    script_id = _require_str(raw, "id", path=f"{path}.id")
    levels_raw = raw.get("levels") or {}
    if not isinstance(levels_raw, dict) or not levels_raw:
        raise CurriculumValidationError(f"{path}.levels must be a non-empty object")
    misconceptions_raw = raw.get("misconceptions") or []
    if not isinstance(misconceptions_raw, list):
        raise CurriculumValidationError(f"{path}.misconceptions must be a list")
    return SocraticScript(
        id=script_id,
        levels={str(k): str(v) for k, v in levels_raw.items()},
        misconceptions=tuple(str(m) for m in misconceptions_raw),
    )


def _parse_rubric(raw: dict[str, Any], *, path: str) -> Rubric:
    rubric_id = _require_str(raw, "id", path=f"{path}.id")
    criteria_raw = raw.get("criteria") or [{"id": "stub", "description": "（stub）", "weight": 1}]
    if not isinstance(criteria_raw, list) or not criteria_raw:
        raise CurriculumValidationError(f"{path}.criteria must be a non-empty list")
    criteria: list[dict[str, Any]] = []
    for item in criteria_raw:
        if not isinstance(item, dict):
            raise CurriculumValidationError(f"{path}.criteria items must be objects")
        criteria.append(dict(item))
    return Rubric(id=rubric_id, criteria=tuple(criteria))
