"""Curriculum domain aggregates (architecture 02 §5.2).

Minimal fields for T3.1. Content is intentionally stub-level until T3.2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.domain.curriculum.status import ContentStatus, CourseVersionStatus


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class NodeObjectives:
    """Per-node learning goals: 前置 / 问题链 / 练习 / 迁移 (北辰 §3)."""

    prerequisites: str
    question_chain: tuple[str, ...]
    practice: str
    transfer: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "prerequisites": self.prerequisites,
            "question_chain": list(self.question_chain),
            "practice": self.practice,
            "transfer": self.transfer,
        }


@dataclass(frozen=True, slots=True)
class SocraticScript:
    """Socratic script bound to a skill node (L0–L4 stub OK for T3.1)."""

    id: str
    levels: dict[str, str]
    misconceptions: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "levels": dict(self.levels),
            "misconceptions": list(self.misconceptions),
        }


@dataclass(frozen=True, slots=True)
class Rubric:
    """Assessment rubric stub (criteria filled in T3.2)."""

    id: str
    criteria: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "criteria": [dict(c) for c in self.criteria],
        }


@dataclass(frozen=True, slots=True)
class SkillNode:
    """Skill DAG node within a course version."""

    id: str
    course_version_id: str
    title: str
    order: int
    prereqs: tuple[str, ...]
    difficulty: str
    bloom_target: str
    script_id: str
    rubric_id: str
    objectives: NodeObjectives
    content_status: ContentStatus = ContentStatus.skeleton

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "course_version_id": self.course_version_id,
            "title": self.title,
            "order": self.order,
            "prereqs": list(self.prereqs),
            "difficulty": self.difficulty,
            "bloom_target": self.bloom_target,
            "script_id": self.script_id,
            "rubric_id": self.rubric_id,
            "objectives": self.objectives.to_dict(),
            "content_status": self.content_status.value,
        }


@dataclass(frozen=True, slots=True)
class Course:
    """Logical course (slug stable across versions)."""

    id: str
    slug: str
    title: str
    theme: str  # C1 | C2 | C3
    completion_project: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "slug": self.slug,
            "title": self.title,
            "theme": self.theme,
            "completion_project": self.completion_project,
        }


@dataclass
class CourseVersion:
    """Versioned curriculum package; only published versions are queryable/lockable."""

    id: str
    course_id: str
    slug: str
    title: str
    theme: str
    semver: str
    status: CourseVersionStatus
    nodes: tuple[SkillNode, ...]
    scripts: dict[str, SocraticScript] = field(default_factory=dict)
    rubrics: dict[str, Rubric] = field(default_factory=dict)
    content_status: ContentStatus = ContentStatus.skeleton
    completion_project: str = ""
    published_at: datetime | None = None
    catalog_ref: str = "course_catalog_v0_mock"

    def to_dict(self, *, include_scripts: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "course_id": self.course_id,
            "slug": self.slug,
            "title": self.title,
            "theme": self.theme,
            "semver": self.semver,
            "status": self.status.value
            if isinstance(self.status, CourseVersionStatus)
            else str(self.status),
            "content_status": self.content_status.value
            if isinstance(self.content_status, ContentStatus)
            else str(self.content_status),
            "completion_project": self.completion_project,
            "published_at": self.published_at.isoformat().replace("+00:00", "Z")
            if self.published_at is not None
            else None,
            "catalog_ref": self.catalog_ref,
            "nodes": [n.to_dict() for n in self.nodes],
        }
        if include_scripts:
            payload["scripts"] = {k: v.to_dict() for k, v in self.scripts.items()}
            payload["rubrics"] = {k: v.to_dict() for k, v in self.rubrics.items()}
        return payload


def copy_course_version(version: CourseVersion) -> CourseVersion:
    """Defensive copy for store isolation."""
    return CourseVersion(
        id=version.id,
        course_id=version.course_id,
        slug=version.slug,
        title=version.title,
        theme=version.theme,
        semver=version.semver,
        status=version.status,
        nodes=tuple(version.nodes),
        scripts=dict(version.scripts),
        rubrics=dict(version.rubrics),
        content_status=version.content_status,
        completion_project=version.completion_project,
        published_at=version.published_at,
        catalog_ref=version.catalog_ref,
    )
