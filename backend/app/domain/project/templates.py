"""v0 completion-project stage templates (C1/C2/C3 share structure).

Aligned with course YAML ``completion_project`` one-liners and catalog
``course_version_id`` / theme codes.
"""

from __future__ import annotations

from app.domain.plan.catalog_v0_mock import (
    COURSE_C1,
    COURSE_C2,
    COURSE_C3,
    DEFAULT_COURSE_VERSION_ID,
)
from app.domain.project.models import ProjectTemplate, StageTemplate

STAGE_DRAFT = "draft_delivery"
STAGE_ACCEPTANCE = "acceptance"


def _shared_stages(*, theme: str) -> tuple[StageTemplate, ...]:
    theme_l = theme.lower()
    return (
        StageTemplate(
            stage_code=STAGE_DRAFT,
            order=1,
            title="草稿交付",
            rubric_ref=f"rub_project_{theme_l}_draft_v0",
            description=(
                "提交完成项目的草稿产物引用（占位 URI/链接即可）并完成自检勾选。"
                "本阶段不执行用户代码。"
            ),
            required_checklist=("has_artifact_link", "self_checked"),
            min_artifact_refs=1,
            min_summary_chars=0,
        ),
        StageTemplate(
            stage_code=STAGE_ACCEPTANCE,
            order=2,
            title="验收通过",
            rubric_ref=f"rub_project_{theme_l}_acceptance_v0",
            description=(
                "对照课纲完成项目验收清单：产物可引用、可解释、可演示。"
                "通过确定性规则验收；可选 Fake Judge 占位不覆盖规则失败。"
            ),
            required_checklist=("meets_rubric", "explainable", "demo_ready"),
            min_artifact_refs=1,
            min_summary_chars=20,
        ),
    )


PROJECT_TEMPLATES: dict[str, ProjectTemplate] = {
    COURSE_C1.course_version_id: ProjectTemplate(
        theme="C1",
        course_version_id=COURSE_C1.course_version_id,
        title="C1 完成项目：技术问答助手",
        completion_project=(
            "完成一个带结构化输出与最小评测脚本的命令行/API「技术问答助手」"
        ),
        stages=_shared_stages(theme="C1"),
    ),
    COURSE_C2.course_version_id: ProjectTemplate(
        theme="C2",
        course_version_id=COURSE_C2.course_version_id,
        title="C2 完成项目：知识库问答",
        completion_project=(
            "完成一个带引用展示与检索质量抽检的个人知识库问答"
        ),
        stages=_shared_stages(theme="C2"),
    ),
    COURSE_C3.course_version_id: ProjectTemplate(
        theme="C3",
        course_version_id=COURSE_C3.course_version_id,
        title="C3 完成项目：迷你 Agent",
        completion_project=(
            "完成一个带工具调用、checkpoint/持久化与基础评测的迷你 Agent"
        ),
        stages=_shared_stages(theme="C3"),
    ),
}


def resolve_project_template(course_version_id: str) -> ProjectTemplate:
    """Resolve template for locked course version; unknown → C1 default."""
    template = PROJECT_TEMPLATES.get(course_version_id)
    if template is not None:
        return template
    return PROJECT_TEMPLATES[DEFAULT_COURSE_VERSION_ID]


def template_for_goal(goal: object) -> ProjectTemplate | None:
    """Personal locked syllabus wins. Catalog fallback only for legacy seeds."""
    from app.domain.classroom.personal_script import locked_personal_draft

    draft = locked_personal_draft(goal)  # type: ignore[arg-type]
    if draft is not None:
        text = str(draft.get("completion_project") or "").strip()
        if not text:
            return None
        course_version_id = getattr(goal, "course_version_id", None) or (
            f"personal:{getattr(goal, 'id', '')}"
        )
        title = str(draft.get("title") or "完成项目")
        return ProjectTemplate(
            theme="personal",
            course_version_id=str(course_version_id),
            title=title[:80],
            completion_project=text,
            stages=_shared_stages(theme="personal"),
        )
    course_version_id = getattr(goal, "course_version_id", None)
    if not course_version_id:
        return None
    return resolve_project_template(str(course_version_id))
