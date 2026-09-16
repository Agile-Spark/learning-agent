"""Goal field clarification without inventing missing values (产品 2.0 §5.1).

Four structured fields:
- tech_topic — 技术主题
- target_outcome — 目标成果
- current_level — 当前基础
- expected_timeline — 期望完成时间

Uncertain extractions are recorded as ambiguities and surfaced as the next
clarification question. Never silently invent field values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

GOAL_FIELD_KEYS: tuple[str, ...] = (
    "tech_topic",
    "target_outcome",
    "current_level",
    "expected_timeline",
)

FIELD_QUESTIONS: dict[str, str] = {
    "tech_topic": "你主要想学的技术主题是什么？（例如 RAG、LangGraph、FastAPI）",
    "target_outcome": "你希望最终完成什么可验证的成果或项目？",
    "current_level": "你目前在该技术上的基础如何？（例如零基础 / 用过教程 / 有过项目经验）",
    "expected_timeline": "你期望在多长时间内完成这个目标？",
}

# Explicit tech tokens only — no fuzzy guessing of unseen stacks.
_TECH_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\blanggraph\b", re.I), "LangGraph"),
    (re.compile(r"\blangchain\b", re.I), "LangChain"),
    (re.compile(r"\brag\b", re.I), "RAG"),
    (re.compile(r"\bfastapi\b", re.I), "FastAPI"),
    (re.compile(r"\bnext\.?js\b", re.I), "Next.js"),
    (re.compile(r"\breact\b", re.I), "React"),
    (re.compile(r"\bpython\b", re.I), "Python"),
    (re.compile(r"\btypescript\b|\bts\b", re.I), "TypeScript"),
    (re.compile(r"\bkubernetes\b|\bk8s\b", re.I), "Kubernetes"),
    (re.compile(r"\bmcp\b", re.I), "MCP"),
    (re.compile(r"\bllm\b", re.I), "LLM"),
    (re.compile(r"\bagents?\b", re.I), "Agent"),
)

_LEVEL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"零基础|完全不会|beginner|no\s+experience|newbie", re.I),
        "beginner",
    ),
    (
        re.compile(r"中级|有一定基础|intermediate|some\s+experience", re.I),
        "intermediate",
    ),
    (
        re.compile(r"高级|熟练|advanced|experienced|production", re.I),
        "advanced",
    ),
)

_TIMELINE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:within\s+)?(\d+)\s*(days?|weeks?|months?|天|周|个?月)",
        re.I,
    ),
    re.compile(r"(一周|两周|一个月|两个月|三个月|半年|一年)", re.I),
)

_OUTCOME_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:build|create|ship|完成|搭建|实现|做一个|做一个)\s+(.+?)(?:\.|$|，|。)",
        re.I,
    ),
    re.compile(
        r"(?:learn to|学会)\s+(.+?)(?:\.|$|，|。)",
        re.I,
    ),
)


@dataclass
class ClarifySnapshot:
    """Structured parse/clarify projection stored under ``parsed_fields``."""

    confirmed: dict[str, str] = field(default_factory=dict)
    ambiguities: list[str] = field(default_factory=list)
    next_question: str | None = None
    next_field: str | None = None
    suggestions: dict[str, str] = field(default_factory=dict)
    clarify_turns: list[dict[str, Any]] = field(default_factory=list)

    def to_parsed_fields(self) -> dict[str, Any]:
        return {
            "confirmed": dict(self.confirmed),
            "ambiguities": list(self.ambiguities),
            "next_question": self.next_question,
            "next_field": self.next_field,
            "suggestions": dict(self.suggestions),
            "clarify_turns": [dict(t) for t in self.clarify_turns],
            "schema_version": 1,
        }

    @classmethod
    def from_parsed_fields(cls, raw: dict[str, Any] | None) -> ClarifySnapshot:
        if not raw:
            return cls()
        confirmed_raw = raw.get("confirmed") or {}
        suggestions_raw = raw.get("suggestions") or {}
        ambiguities_raw = raw.get("ambiguities") or []
        turns_raw = raw.get("clarify_turns") or []
        confirmed = {
            str(k): str(v).strip()
            for k, v in confirmed_raw.items()
            if str(v).strip() and str(k) in GOAL_FIELD_KEYS
        }
        suggestions = {
            str(k): str(v).strip()
            for k, v in suggestions_raw.items()
            if str(v).strip() and str(k) in GOAL_FIELD_KEYS
        }
        ambiguities = [
            str(a)
            for a in ambiguities_raw
            if str(a) in GOAL_FIELD_KEYS and str(a) not in confirmed
        ]
        turns: list[dict[str, Any]] = []
        if isinstance(turns_raw, list):
            turns = [dict(t) for t in turns_raw if isinstance(t, dict)]
        next_field = raw.get("next_field")
        next_question = raw.get("next_question")
        snap = cls(
            confirmed=confirmed,
            ambiguities=ambiguities,
            next_question=str(next_question) if next_question else None,
            next_field=str(next_field) if next_field in GOAL_FIELD_KEYS else None,
            suggestions=suggestions,
            clarify_turns=turns,
        )
        snap.refresh_open_fields()
        return snap

    def refresh_open_fields(self) -> None:
        """Recompute ambiguities + next question from confirmed only (no invention)."""
        open_fields = [k for k in GOAL_FIELD_KEYS if k not in self.confirmed]
        self.ambiguities = open_fields
        if not open_fields:
            self.next_field = None
            self.next_question = None
            return
        self.next_field = open_fields[0]
        self.next_question = FIELD_QUESTIONS[self.next_field]


def _extract_tech(text: str) -> str | None:
    hits = [label for pattern, label in _TECH_PATTERNS if pattern.search(text)]
    # Only accept a single clear hit; multiple distinct stacks → ambiguous.
    unique = list(dict.fromkeys(hits))
    if len(unique) == 1:
        return unique[0]
    return None


def _extract_level(text: str) -> str | None:
    for pattern, label in _LEVEL_PATTERNS:
        if pattern.search(text):
            return label
    return None


def _extract_timeline(text: str) -> str | None:
    for pattern in _TIMELINE_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(0).strip()
    return None


def _extract_outcome(text: str) -> str | None:
    for pattern in _OUTCOME_PATTERNS:
        match = pattern.search(text)
        if match:
            value = match.group(1).strip(" .,，。")
            if len(value) >= 3:
                return value
    return None


def initial_parse(raw_text: str) -> ClarifySnapshot:
    """Parse free text into confirmed fields + open ambiguities.

    Values are only confirmed when extraction is unambiguous. Partial cues may
    appear under ``suggestions`` but never become confirmed without user input.
    """
    text = raw_text.strip()
    snap = ClarifySnapshot()
    extractors = {
        "tech_topic": _extract_tech,
        "target_outcome": _extract_outcome,
        "current_level": _extract_level,
        "expected_timeline": _extract_timeline,
    }
    for key, extractor in extractors.items():
        value = extractor(text)
        if value:
            # Conservative: tech/level/timeline with explicit patterns → confirmed.
            # Outcome phrases are suggestions only until user affirms via clarify
            # (product: 歧义不臆造 — project wording is often underspecified).
            if key == "target_outcome":
                snap.suggestions[key] = value
            else:
                snap.confirmed[key] = value
    snap.refresh_open_fields()
    return snap


def apply_clarify_answers(
    snap: ClarifySnapshot,
    *,
    answers: dict[str, str],
    message: str | None = None,
) -> ClarifySnapshot:
    """Apply user answers. Unknown keys ignored; empty values do not invent."""
    cleaned_answers: dict[str, str] = {}
    for key, value in answers.items():
        if key not in GOAL_FIELD_KEYS:
            continue
        cleaned = value.strip()
        if cleaned:
            cleaned_answers[key] = cleaned

    # Free-text message answers the current next_field only when no keyed answer.
    msg = (message or "").strip()
    if msg and snap.next_field and snap.next_field not in cleaned_answers:
        cleaned_answers[snap.next_field] = msg

    for key, value in cleaned_answers.items():
        snap.confirmed[key] = value
        snap.suggestions.pop(key, None)

    if cleaned_answers or msg:
        snap.clarify_turns.append(
            {
                "answers": dict(cleaned_answers),
                "message": msg or None,
            }
        )

    snap.refresh_open_fields()
    return snap
