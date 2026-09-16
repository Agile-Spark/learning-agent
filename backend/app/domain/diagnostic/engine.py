"""Deterministic diagnostic rule engine (no LLM; 灵枢 T2.2 §5)."""

from __future__ import annotations

from typing import Any

from app.domain.diagnostic.bank_v0_mock import (
    BANK_REF,
    DISCLAIMER,
    MISCONCEPTION_LABELS,
    QUESTIONS,
    QUESTIONS_BY_ID,
    RETRY_ONLY_SCHEMA_PATTERNS,
    SHORT_TEXT_KEYWORDS,
    SOFT_SKIP_PHRASES,
    BankQuestion,
)
from app.domain.diagnostic.models import (
    AnswerRecord,
    AnswerResult,
    CapabilitySummary,
    LevelHint,
    MisconceptionCandidate,
    ThemeHint,
)


def get_question(question_id: str) -> BankQuestion | None:
    return QUESTIONS_BY_ID.get(question_id)


def expected_question_id(answered_count: int) -> str | None:
    """Strict sequential order: next unanswered question, or None when complete."""
    if answered_count < 0 or answered_count >= len(QUESTIONS):
        return None
    return QUESTIONS[answered_count].question_id


def question_to_public(q: BankQuestion) -> dict[str, Any]:
    """Client-safe item — no correct_option_id / rubric / keyword tables."""
    options: list[dict[str, str]] | None = None
    if q.options is not None:
        options = [{"id": o.id, "label": o.label} for o in q.options]
    return {
        "question_id": q.question_id,
        "order": q.order,
        "skill_theme": q.skill_theme,
        "item_type": q.item_type,
        "stem": q.stem,
        "options": options,
        "estimated_seconds": q.estimated_seconds,
    }


def grade_mcq(question: BankQuestion, option_id: str) -> AnswerResult:
    if option_id == question.correct_option_id:
        return AnswerResult(
            verdict="correct",
            score=1.0,
            misconception_ids=[],
            feedback_short=question.feedback_correct[:200],
        )
    mis_id = question.misconception_by_option.get(option_id)
    return AnswerResult(
        verdict="incorrect",
        score=0.0,
        misconception_ids=[mis_id] if mis_id else [],
        feedback_short=question.feedback_incorrect[:200],
    )


def _normalize_short_text(text: str) -> str:
    return text.strip().lower()


def _is_soft_skip(text: str) -> bool:
    normalized = _normalize_short_text(text)
    if not normalized:
        return False
    for phrase in SOFT_SKIP_PHRASES:
        if phrase in normalized:
            # Soft-skip only when the whole answer is essentially uncertainty.
            # Allow short answers that are just the phrase (± punctuation).
            stripped = (
                normalized.replace("。", "")
                .replace(".", "")
                .replace("！", "")
                .replace("!", "")
                .replace("？", "")
                .replace("?", "")
                .strip()
            )
            if stripped == phrase or len(stripped) <= len(phrase) + 4:
                return True
    return False


def _has_keyword(text: str) -> bool:
    normalized = _normalize_short_text(text)
    return any(kw in normalized for kw in SHORT_TEXT_KEYWORDS)


def _retry_only_misconception(text: str) -> list[str]:
    normalized = _normalize_short_text(text)
    for pattern in RETRY_ONLY_SCHEMA_PATTERNS:
        if pattern.lower() in normalized:
            return ["mis_retry_only_schema"]
    return []


def grade_short_text(question: BankQuestion, text: str) -> AnswerResult:
    """Heuristic grading for Q4 — deterministic; never grants mastery."""
    if _is_soft_skip(text):
        return AnswerResult(
            verdict="skipped_soft",
            score=0.0,
            misconception_ids=[],
            feedback_short=question.feedback_skipped[:200],
        )
    mis_ids = _retry_only_misconception(text)
    if _has_keyword(text):
        return AnswerResult(
            verdict="correct",
            score=1.0,
            misconception_ids=mis_ids,
            feedback_short=question.feedback_correct[:200],
        )
    return AnswerResult(
        verdict="partial",
        score=0.5,
        misconception_ids=mis_ids,
        feedback_short=question.feedback_partial[:200],
    )


def grade_answer(
    question: BankQuestion,
    *,
    kind: str,
    option_id: str | None,
    text: str | None,
) -> AnswerResult:
    if question.item_type == "mcq":
        assert option_id is not None
        return grade_mcq(question, option_id)
    assert text is not None
    return grade_short_text(question, text)


def _level_from_avg(avg: float) -> LevelHint:
    if avg >= 0.84:
        return "solid_hint"
    if avg >= 0.4:
        return "developing"
    return "emerging"


_LEVEL_NARRATIVE: dict[LevelHint, str] = {
    "solid_hint": "信号偏扎实",
    "developing": "仍需课堂验证",
    "emerging": "起步信号偏弱，建议优先加强",
}


def aggregate_capability(
    answers: list[AnswerRecord],
) -> tuple[CapabilitySummary, list[MisconceptionCandidate]]:
    """Build capability_summary + misconception candidates. No mastery writes."""
    by_theme: dict[str, list[tuple[str, float]]] = {}
    for record in answers:
        q = QUESTIONS_BY_ID.get(record.question_id)
        if q is None:
            continue
        theme = q.skill_theme
        if theme == "PREF":
            continue
        by_theme.setdefault(theme, []).append((record.question_id, record.result.score))

    themes: list[ThemeHint] = []
    for theme in ("C1", "C2", "C3"):
        entries = by_theme.get(theme) or []
        if not entries:
            continue
        avg = sum(s for _, s in entries) / len(entries)
        themes.append(
            ThemeHint(
                theme=theme,
                level_hint=_level_from_avg(avg),
                evidence_question_ids=[qid for qid, _ in entries],
            )
        )

    parts = [
        f"{t.theme} {_LEVEL_NARRATIVE[t.level_hint]}" for t in themes
    ]
    narrative = "；".join(parts) if parts else "诊断已完成，能力信号待课堂验证。"
    narrative = f"{narrative}。建议在后续课堂中验证，不代表已掌握。"

    # path_hint: weakest theme by level order
    order = {"emerging": 0, "developing": 1, "solid_hint": 2}
    path_hint: str | None = None
    if themes:
        weakest = min(themes, key=lambda t: order[t.level_hint])
        path_hint = f"建议优先加强 {weakest.theme} 相关主题（文案建议，非路径裁剪）。"

    summary = CapabilitySummary(
        schema_version=1,
        bank_ref=BANK_REF,
        themes=themes,
        narrative=narrative[:2000],
        path_hint=path_hint,
        confidence=0.6,
        disclaimer=DISCLAIMER,
    )

    candidates: list[MisconceptionCandidate] = []
    seen: set[str] = set()
    for record in answers:
        for mid in record.result.misconception_ids:
            if mid in seen:
                continue
            seen.add(mid)
            meta = MISCONCEPTION_LABELS.get(mid)
            if meta is None:
                continue
            label, theme = meta
            candidates.append(
                MisconceptionCandidate(
                    id=mid,
                    label=label,
                    theme=theme,
                    source_question_id=record.question_id,
                    status="candidate",
                )
            )

    return summary, candidates


def misconceptions_for_result(
    question_id: str,
    result: AnswerResult,
) -> list[MisconceptionCandidate]:
    """Incremental candidates from a single answer (mid-session)."""
    out: list[MisconceptionCandidate] = []
    for mid in result.misconception_ids:
        meta = MISCONCEPTION_LABELS.get(mid)
        if meta is None:
            continue
        label, theme = meta
        out.append(
            MisconceptionCandidate(
                id=mid,
                label=label,
                theme=theme,
                source_question_id=question_id,
                status="candidate",
            )
        )
    return out
