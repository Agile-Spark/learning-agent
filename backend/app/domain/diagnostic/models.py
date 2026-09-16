"""Diagnostic session snapshot models (embedded on Goal; 灵枢 T2.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from app.domain.diagnostic.bank_v0_mock import (
    BANK_REF,
    BANK_VERSION,
    REQUIRED_QUESTION_COUNT,
)

SessionStatus = Literal["in_progress", "completed"]
Verdict = Literal["correct", "incorrect", "partial", "skipped_soft"]
LevelHint = Literal["emerging", "developing", "solid_hint"]


@dataclass
class AnswerResult:
    verdict: Verdict
    score: float
    misconception_ids: list[str] = field(default_factory=list)
    feedback_short: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "score": self.score,
            "misconception_ids": list(self.misconception_ids),
            "feedback_short": self.feedback_short,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> AnswerResult:
        return cls(
            verdict=str(raw.get("verdict", "partial")),  # type: ignore[arg-type]
            score=float(raw.get("score", 0.0)),
            misconception_ids=[str(x) for x in (raw.get("misconception_ids") or [])],
            feedback_short=str(raw.get("feedback_short") or "")[:200],
        )


@dataclass
class AnswerRecord:
    question_id: str
    answer: dict[str, Any]
    result: AnswerResult
    client_answer_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "answer": dict(self.answer),
            "result": self.result.to_dict(),
            "client_answer_id": self.client_answer_id,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> AnswerRecord:
        result_raw = raw.get("result") or {}
        return cls(
            question_id=str(raw["question_id"]),
            answer=dict(raw.get("answer") or {}),
            result=AnswerResult.from_dict(result_raw if isinstance(result_raw, dict) else {}),
            client_answer_id=(
                str(raw["client_answer_id"])
                if raw.get("client_answer_id") is not None
                else None
            ),
        )


@dataclass
class ThemeHint:
    theme: str
    level_hint: LevelHint
    evidence_question_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "theme": self.theme,
            "level_hint": self.level_hint,
            "evidence_question_ids": list(self.evidence_question_ids),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ThemeHint:
        return cls(
            theme=str(raw.get("theme", "")),
            level_hint=str(raw.get("level_hint", "emerging")),  # type: ignore[arg-type]
            evidence_question_ids=[
                str(x) for x in (raw.get("evidence_question_ids") or [])
            ],
        )


@dataclass
class CapabilitySummary:
    schema_version: int
    bank_ref: str
    themes: list[ThemeHint]
    narrative: str
    path_hint: str | None
    confidence: float
    disclaimer: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "bank_ref": self.bank_ref,
            "themes": [t.to_dict() for t in self.themes],
            "narrative": self.narrative,
            "path_hint": self.path_hint,
            "confidence": self.confidence,
            "disclaimer": self.disclaimer,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> CapabilitySummary:
        themes_raw = raw.get("themes") or []
        themes = [
            ThemeHint.from_dict(t) for t in themes_raw if isinstance(t, dict)
        ]
        return cls(
            schema_version=int(raw.get("schema_version", 1)),
            bank_ref=str(raw.get("bank_ref", BANK_REF)),
            themes=themes,
            narrative=str(raw.get("narrative") or ""),
            path_hint=(
                str(raw["path_hint"]) if raw.get("path_hint") is not None else None
            ),
            confidence=float(raw.get("confidence", 0.6)),
            disclaimer=str(raw.get("disclaimer") or ""),
        )


@dataclass
class MisconceptionCandidate:
    id: str
    label: str
    theme: str
    source_question_id: str
    status: Literal["candidate"] = "candidate"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "theme": self.theme,
            "source_question_id": self.source_question_id,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> MisconceptionCandidate:
        return cls(
            id=str(raw.get("id", "")),
            label=str(raw.get("label", "")),
            theme=str(raw.get("theme", "")),
            source_question_id=str(raw.get("source_question_id", "")),
            status="candidate",
        )


@dataclass
class DiagnosticSnapshot:
    """Persisted under ``GoalEntity.diagnostic_json``."""

    bank_ref: str = BANK_REF
    bank_version: str = BANK_VERSION
    session_status: SessionStatus = "in_progress"
    answers: list[AnswerRecord] = field(default_factory=list)
    capability_summary: CapabilitySummary | None = None
    misconceptions_candidates: list[MisconceptionCandidate] = field(
        default_factory=list
    )
    schema_version: int = 1

    @property
    def answered_ids(self) -> list[str]:
        return [a.question_id for a in self.answers]

    @property
    def answered_count(self) -> int:
        return len(self.answers)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "bank_ref": self.bank_ref,
            "bank_version": self.bank_version,
            "session_status": self.session_status,
            "answers": [a.to_dict() for a in self.answers],
            "capability_summary": (
                self.capability_summary.to_dict()
                if self.capability_summary is not None
                else None
            ),
            "misconceptions_candidates": [
                m.to_dict() for m in self.misconceptions_candidates
            ],
            "required_question_count": REQUIRED_QUESTION_COUNT,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> DiagnosticSnapshot | None:
        if not raw:
            return None
        answers_raw = raw.get("answers") or []
        answers = [
            AnswerRecord.from_dict(a) for a in answers_raw if isinstance(a, dict)
        ]
        summary_raw = raw.get("capability_summary")
        summary = (
            CapabilitySummary.from_dict(summary_raw)
            if isinstance(summary_raw, dict)
            else None
        )
        misc_raw = raw.get("misconceptions_candidates") or []
        misc = [
            MisconceptionCandidate.from_dict(m)
            for m in misc_raw
            if isinstance(m, dict)
        ]
        status = str(raw.get("session_status") or "in_progress")
        if status not in {"in_progress", "completed"}:
            status = "in_progress"
        return cls(
            schema_version=int(raw.get("schema_version", 1)),
            bank_ref=str(raw.get("bank_ref") or BANK_REF),
            bank_version=str(raw.get("bank_version") or BANK_VERSION),
            session_status=status,  # type: ignore[arg-type]
            answers=answers,
            capability_summary=summary,
            misconceptions_candidates=misc,
        )

    @classmethod
    def new_session(cls) -> DiagnosticSnapshot:
        return cls(
            bank_ref=BANK_REF,
            bank_version=BANK_VERSION,
            session_status="in_progress",
            answers=[],
            capability_summary=None,
            misconceptions_candidates=[],
        )
