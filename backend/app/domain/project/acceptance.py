"""Deterministic project stage acceptance (+ optional Fake Judge placeholder).

Does **not** execute untrusted user code. Artifacts are metadata / URI refs only.
"""

from __future__ import annotations

from typing import Any

from app.domain.project.models import (
    ProjectStageRecord,
    StageAcceptanceResult,
)

REASON_ARTIFACT_MISSING = "artifact_refs_missing"
REASON_ARTIFACT_EMPTY = "artifact_ref_empty"
REASON_CHECKLIST_INCOMPLETE = "checklist_incomplete"
REASON_SUMMARY_TOO_SHORT = "summary_too_short"
REASON_STAGE_NOT_AVAILABLE = "stage_not_available"
REASON_RULES_PASSED = "rules_passed"
REASON_FAKE_JUDGE_PASS = "fake_judge_pass"
REASON_FAKE_JUDGE_SKIP = "fake_judge_skipped"


def evaluate_stage_submission(
    stage: ProjectStageRecord,
    *,
    artifact_refs: list[str],
    checklist: dict[str, bool],
    summary: str | None,
    use_fake_judge: bool = False,
) -> StageAcceptanceResult:
    """Apply deterministic gates; Fake Judge never overrides a rule failure."""
    reasons: list[str] = []

    if stage.status != "available":
        return StageAcceptanceResult(
            passed=False,
            reason_codes=(REASON_STAGE_NOT_AVAILABLE,),
            fake_judge_used=False,
            fake_judge_passed=None,
        )

    cleaned_refs = [r.strip() for r in artifact_refs if isinstance(r, str)]
    if len(cleaned_refs) < stage.min_artifact_refs:
        reasons.append(REASON_ARTIFACT_MISSING)
    elif any(not r for r in cleaned_refs):
        reasons.append(REASON_ARTIFACT_EMPTY)

    for key in stage.required_checklist:
        if not bool(checklist.get(key)):
            reasons.append(REASON_CHECKLIST_INCOMPLETE)
            break

    summary_text = (summary or "").strip()
    if stage.min_summary_chars > 0 and len(summary_text) < stage.min_summary_chars:
        reasons.append(REASON_SUMMARY_TOO_SHORT)

    if reasons:
        # Unique while preserving order
        seen: set[str] = set()
        ordered: list[str] = []
        for code in reasons:
            if code not in seen:
                seen.add(code)
                ordered.append(code)
        return StageAcceptanceResult(
            passed=False,
            reason_codes=tuple(ordered),
            fake_judge_used=False,
            fake_judge_passed=None,
        )

    fake_used = False
    fake_passed: bool | None = None
    pass_reasons: list[str] = [REASON_RULES_PASSED]
    if use_fake_judge:
        fake_used = True
        fake_passed = True  # placeholder always agrees when rules passed
        pass_reasons.append(REASON_FAKE_JUDGE_PASS)
    else:
        pass_reasons.append(REASON_FAKE_JUDGE_SKIP)

    return StageAcceptanceResult(
        passed=True,
        reason_codes=tuple(pass_reasons),
        fake_judge_used=fake_used,
        fake_judge_passed=fake_passed,
    )


def normalize_submit_body(
    *,
    artifact_refs: list[str] | None,
    checklist: dict[str, Any] | None,
    summary: str | None,
    use_fake_judge: bool = False,
) -> dict[str, Any]:
    """Canonical body for idempotency hashing."""
    refs = [str(r).strip() for r in (artifact_refs or [])]
    checks = {
        str(k): bool(v) for k, v in sorted((checklist or {}).items(), key=lambda kv: kv[0])
    }
    return {
        "artifact_refs": refs,
        "checklist": checks,
        "summary": summary,
        "use_fake_judge": bool(use_fake_judge),
    }
