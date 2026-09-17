"""Rule-based plan generator (灵枢 T2.3) — no LLM, no skip from diagnostics."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.domain.diagnostic.bank_v0_mock import DISCLAIMER
from app.domain.diagnostic.models import DiagnosticSnapshot
from app.domain.plan.catalog_v0_mock import (
    CATALOG_REF,
    CATALOG_VERSION,
    CourseVersion,
    map_tech_topic_to_course_version_id,
    topological_path_nodes,
)

PLAN_SCHEMA_VERSION = 1
PLAN_RULE_ID = "plan_rule"
PLAN_RULE_VERSION = "0.1.0"
RESPONSE_SCHEMA = "PlanDocumentV1"

# Forbidden affirmative skip / mastery claims (北辰 §5.3 / PLAN-07).
# Disclaimer may say「不会自动跳过」— that negation is required.
_FORBIDDEN_SKIP_PHRASES: frozenset[str] = frozenset(
    {
        "已掌握可跳过",
        "系统已自动跳过",
    }
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sanitize_untrusted(text: str) -> str:
    """Strip affirmative skip/mastery claims from user/diagnostic text before display."""
    out = text
    for phrase in _FORBIDDEN_SKIP_PHRASES:
        out = out.replace(phrase, "")
    return out


def schedule_hint_for_timeline(expected_timeline: str | None) -> str:
    timeline = _sanitize_untrusted((expected_timeline or "").strip())
    if timeline:
        return (
            f"按你期望的时间（{timeline}）安排下列 **全部** 节点，节奏仅供参考。"
        )
    return "未提供时间偏好；按默认顺序学习全部节点。"


def build_explanation(
    *,
    tech_topic: str,
    course: CourseVersion,
    narrative: str,
    path_hint: str | None,
) -> str:
    topic = _sanitize_untrusted(tech_topic)
    narr = _sanitize_untrusted(narrative)
    hint = _sanitize_untrusted((path_hint or "").strip())
    hint_part = f"{hint} " if hint else ""
    return (
        f"根据你确认的主题「{topic}」，为你匹配 mock 课程「{course.title}」"
        f"（`{course.course_version_id}`）。下面列出该版本的全部学习节点，"
        f"需按顺序在课堂中完成。诊断摘要仅供参考：{narr}。"
        f"{hint_part}系统不会因诊断成绩自动跳过任何节点。"
    )


def _assert_no_forbidden_skip_copy(*texts: str) -> None:
    joined = "\n".join(texts)
    for phrase in _FORBIDDEN_SKIP_PHRASES:
        if phrase in joined:
            raise ValueError(f"forbidden skip copy in plan text: {phrase}")


def generate_plan_document(
    *,
    diagnostic: DiagnosticSnapshot,
    tech_topic: str | None,
    expected_timeline: str | None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a full-path PlanDocument dict from store diagnostic + clarify fields.

    Never skips nodes based on capability_summary level_hint.
    """
    if diagnostic.session_status != "completed":
        raise ValueError("diagnostic session must be completed")
    if diagnostic.capability_summary is None:
        raise ValueError("capability_summary is required")

    course_version_id = map_tech_topic_to_course_version_id(tech_topic)
    # Prefer CurriculumStore published versions; empty store falls back to mock catalog.
    # Lazy import avoids curriculum ↔ plan package cycles at module load.
    from app.domain.curriculum.catalog_adapter import resolve_published_course

    course = resolve_published_course(course_version_id)
    if course is None:
        raise RuntimeError(f"catalog missing published course {course_version_id}")

    ordered = topological_path_nodes(course)
    if len(ordered) != len(course.nodes):
        raise RuntimeError("path node count mismatch after topological sort")

    nodes: list[dict[str, Any]] = []
    for idx, node in enumerate(ordered, start=1):
        nodes.append(
            {
                "node_id": node.node_id,
                "order": idx,
                "title": node.title,
                "prereqs": list(node.prereqs),
                "skipped": False,
                "skip_reason": None,
            }
        )

    summary = diagnostic.capability_summary
    topic_label = (tech_topic or "").strip() or "（未命名主题）"
    explanation = build_explanation(
        tech_topic=topic_label,
        course=course,
        narrative=summary.narrative,
        path_hint=summary.path_hint,
    )
    schedule = schedule_hint_for_timeline(expected_timeline)
    _assert_no_forbidden_skip_copy(explanation, schedule, DISCLAIMER)

    advisory: dict[str, Any] = {
        "source": "diagnostic_json",
        "bank_ref": diagnostic.bank_ref,
        "capability_summary": summary.to_dict(),
        "misconceptions_candidates": [
            m.to_dict() for m in diagnostic.misconceptions_candidates
        ],
        "used_for_routing": False,
    }

    doc: dict[str, Any] = {
        "schema_version": PLAN_SCHEMA_VERSION,
        "catalog_ref": CATALOG_REF,
        "catalog_version": CATALOG_VERSION,
        "course_version_id": course.course_version_id,
        "course_slug": course.slug,
        "course_title": course.title,
        "locked": False,
        "revision_status": "current",
        "path": {
            "node_count": len(nodes),
            "nodes": nodes,
        },
        "explanation": explanation,
        "disclaimer": DISCLAIMER,
        "diagnostic_advisory": advisory,
        "schedule_hint": schedule,
        "model": {
            "gateway_role": "plan",
            "prompt_ref": {"id": PLAN_RULE_ID, "version": PLAN_RULE_VERSION},
            "model_policy_ref": CATALOG_REF,
            "response_schema": RESPONSE_SCHEMA,
            "risk_tier": "low",
        },
        "generated_at": generated_at or _utc_now_iso(),
    }

    # Hard invariants for PLAN-07 / PLAN-08.
    assert doc["path"]["node_count"] == len(course.nodes)
    assert all(n["skipped"] is False for n in nodes)
    assert doc["disclaimer"] == DISCLAIMER
    assert doc["diagnostic_advisory"]["used_for_routing"] is False
    return doc


def mark_plan_stale(plan: dict[str, Any]) -> dict[str, Any]:
    """Retain previous plan for对照; mark revision_status=stale (PLAN-REV-1)."""
    out = dict(plan)
    out["revision_status"] = "stale"
    out["locked"] = False
    return out


def mark_plan_locked(plan: dict[str, Any]) -> dict[str, Any]:
    out = dict(plan)
    out["locked"] = True
    out["revision_status"] = "locked"
    return out


def plan_needs_regeneration(plan: dict[str, Any] | None) -> bool:
    if plan is None:
        return True
    if plan.get("revision_status") == "stale":
        return True
    if plan.get("catalog_ref") != CATALOG_REF:
        return True
    path = plan.get("path") or {}
    nodes = path.get("nodes") or []
    if not nodes or int(path.get("node_count") or 0) != len(nodes):
        return True
    return False
