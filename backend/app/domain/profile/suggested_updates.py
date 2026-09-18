"""N-02 SuggestedProfileUpdates schema + confirm merge helpers (MVP-5.2).

Chat / Fake produce structured drafts; confirm write is application-owned
(玄武 T-BE-5202). A1 silent keyword merge is orthogonal — do not disable it here.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

SCHEMA_VERSION = "SuggestedProfileUpdatesV1"

SocraticDialBase = Literal["explain", "hint", "challenge"]
VALID_SOCRATIC_DIAL: frozenset[str] = frozenset({"explain", "hint", "challenge"})

MAX_NOTES_CODEPOINTS = 500

# Reject draft objects that look like secret / prototype pollution payloads.
_FORBIDDEN_KEY_PATTERN = re.compile(
    r"(api[_-]?key|password|secret|authorization|cookie|token|__proto__|constructor)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class SuggestedProfileUpdates:
    tech_basics: dict[str, Any] | None = None
    preferences: dict[str, Any] | None = None
    socratic_dial_base: SocraticDialBase | None = None
    notes: str | None = None
    confidence: float | None = None
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "tech_basics": dict(self.tech_basics) if self.tech_basics is not None else None,
            "preferences": (
                dict(self.preferences) if self.preferences is not None else None
            ),
            "socratic_dial_base": self.socratic_dial_base,
            "notes": self.notes,
            "confidence": self.confidence,
            "schema_version": self.schema_version,
        }


def _has_forbidden_keys(obj: Mapping[str, Any], *, depth: int = 0) -> bool:
    if depth > 4:
        return True
    for key, value in obj.items():
        if _FORBIDDEN_KEY_PATTERN.search(str(key)):
            return True
        if isinstance(value, Mapping) and _has_forbidden_keys(value, depth=depth + 1):
            return True
    return False


def _sanitize_object(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        return None
    raw = dict(value)
    if not raw:
        return None
    if _has_forbidden_keys(raw):
        return None
    # Soft size guard — oversized blobs rejected as invalid structure.
    if len(str(raw)) > 8_000:
        return None
    return raw


def _clip_notes(notes: str | None) -> str | None:
    if notes is None:
        return None
    text = str(notes).strip()
    if not text:
        return None
    if len(text) <= MAX_NOTES_CODEPOINTS:
        return text
    return text[: MAX_NOTES_CODEPOINTS - 1] + "…"


def parse_suggested_profile_updates(
    raw: Any,
) -> SuggestedProfileUpdates | None:
    """Validate model/Fake draft. Invalid → None (never half-dirty write)."""
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        return None
    # Any forbidden key in the payload rejects the whole draft.
    if _has_forbidden_keys(raw):
        return None

    tech = _sanitize_object(raw.get("tech_basics"))
    prefs = _sanitize_object(raw.get("preferences"))

    dial_raw = raw.get("socratic_dial_base")
    dial: SocraticDialBase | None = None
    if dial_raw is not None:
        dial_str = str(dial_raw).strip().lower()
        if dial_str not in VALID_SOCRATIC_DIAL:
            return None
        dial = dial_str  # type: ignore[assignment]

    notes = _clip_notes(raw.get("notes") if raw.get("notes") is not None else None)

    confidence: float | None = None
    if raw.get("confidence") is not None:
        try:
            confidence = float(raw["confidence"])
        except (TypeError, ValueError):
            return None
        if confidence < 0.0 or confidence > 1.0:
            return None

    schema_version = str(raw.get("schema_version") or SCHEMA_VERSION)
    draft = SuggestedProfileUpdates(
        tech_basics=tech,
        preferences=prefs,
        socratic_dial_base=dial,
        notes=notes,
        confidence=confidence,
        schema_version=schema_version,
    )
    if not has_structured_draft(draft):
        return None
    return draft


def has_structured_draft(draft: SuggestedProfileUpdates | Mapping[str, Any] | None) -> bool:
    """D1 / CTA ready predicate (灵枢 §2.2) — independent of A1 silent writes."""
    if draft is None:
        return False
    if isinstance(draft, SuggestedProfileUpdates):
        tech = draft.tech_basics
        prefs = draft.preferences
        dial = draft.socratic_dial_base
        notes = draft.notes
    else:
        tech = draft.get("tech_basics")
        prefs = draft.get("preferences")
        dial = draft.get("socratic_dial_base")
        notes = draft.get("notes")

    if isinstance(tech, Mapping) and len(tech) > 0:
        return True
    if isinstance(prefs, Mapping) and len(prefs) > 0:
        return True
    if dial is not None and str(dial) in VALID_SOCRATIC_DIAL:
        return True
    if isinstance(notes, str) and notes.strip():
        return True
    return False


@dataclass(frozen=True, slots=True)
class PendingProfileDraft:
    source_turn_id: str
    suggested_profile_updates: SuggestedProfileUpdates
    updated_at: str
    has_structure: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_turn_id": self.source_turn_id,
            "updated_at": self.updated_at,
            "suggested_profile_updates": self.suggested_profile_updates.to_dict(),
            "has_structure": self.has_structure,
        }

    def public_summary(self) -> dict[str, Any]:
        """CTA-facing subset (Chat / GET profile pending_draft)."""
        notes = self.suggested_profile_updates.notes
        return {
            "has_structure": self.has_structure,
            "notes": notes,
            "source_turn_id": self.source_turn_id,
        }


def build_pending_profile_draft(
    *,
    source_turn_id: str,
    suggested: SuggestedProfileUpdates,
    updated_at: datetime | None = None,
) -> PendingProfileDraft:
    ts = (updated_at or datetime.now(UTC)).isoformat()
    return PendingProfileDraft(
        source_turn_id=source_turn_id,
        suggested_profile_updates=suggested,
        updated_at=ts,
        has_structure=True,
    )


def read_pending_profile_draft(
    profile_json: Mapping[str, Any] | None,
) -> PendingProfileDraft | None:
    if not isinstance(profile_json, Mapping):
        return None
    raw = profile_json.get("pending_profile_draft")
    if not isinstance(raw, Mapping):
        return None
    suggested = parse_suggested_profile_updates(raw.get("suggested_profile_updates"))
    if suggested is None:
        return None
    source = str(raw.get("source_turn_id") or "")
    updated = str(raw.get("updated_at") or "")
    return PendingProfileDraft(
        source_turn_id=source,
        suggested_profile_updates=suggested,
        updated_at=updated,
        has_structure=has_structured_draft(suggested),
    )


@dataclass(frozen=True, slots=True)
class ConfirmMergeResult:
    """Merged authoritative field projection — caller bumps profile_version."""

    tech_basics: dict[str, Any]
    preferences: dict[str, Any]
    socratic_dial_base: str | None
    profile_json_patch: dict[str, Any]


def merge_suggested_into_authoritative(
    *,
    tech_basics: Mapping[str, Any],
    preferences: Mapping[str, Any],
    socratic_dial_base: str | None,
    profile_json: Mapping[str, Any],
    draft: SuggestedProfileUpdates,
) -> ConfirmMergeResult:
    """整份定稿 merge: non-null draft fields overwrite; null keeps authority.

    Does not delete ``role``. Clears pending draft in returned profile_json_patch.
    Silent A1 writes already in authority are overwritten only when draft sets them.
    """
    new_tech = dict(tech_basics)
    new_prefs = dict(preferences)
    new_dial = socratic_dial_base
    patch = dict(profile_json)

    if draft.tech_basics is not None:
        new_tech = dict(draft.tech_basics)
        patch["tech_basics"] = dict(new_tech)
    if draft.preferences is not None:
        new_prefs = dict(draft.preferences)
        patch["preferences"] = dict(new_prefs)
    if draft.socratic_dial_base is not None:
        new_dial = draft.socratic_dial_base
    if draft.notes is not None and draft.notes.strip():
        patch["summary"] = draft.notes.strip()

    patch["pending_profile_draft"] = None
    patch["last_confirmed_at"] = datetime.now(UTC).isoformat()
    patch.pop("pending_suggested_updates", None)

    return ConfirmMergeResult(
        tech_basics=new_tech,
        preferences=new_prefs,
        socratic_dial_base=new_dial,
        profile_json_patch=patch,
    )


# --- Fake / heuristic extractors (CI-visible structure; not authoritative write) ---

_STACK_KEYWORDS: dict[str, str] = {
    "python": "python",
    "typescript": "typescript",
    "javascript": "javascript",
    "react": "react",
    "fastapi": "fastapi",
    "langgraph": "langgraph",
    "rust": "rust",
    "go": "go",
}


def fake_extract_suggested_updates(user_message: str) -> SuggestedProfileUpdates | None:
    """Deterministic Fake draft from explicit stack / preference cues."""
    text = (user_message or "").strip()
    if not text:
        return None
    lower = text.lower()
    # Pure greeting → no structure (PC-D1-02).
    greetings = {"你好", "hello", "hi", "hey", "您好"}
    if lower in greetings or text in greetings:
        return None

    stacks = [name for key, name in _STACK_KEYWORDS.items() if key in lower]
    tech: dict[str, Any] | None = None
    if stacks:
        tech = {"mentioned_stacks": stacks, "primary": stacks[0]}

    prefs: dict[str, Any] | None = None
    dial: SocraticDialBase | None = None
    if "苏格拉底" in text or "socratic" in lower:
        prefs = {**(prefs or {}), "style": "socratic"}
        dial = "hint"
    if "类比" in text or "analogy" in lower:
        prefs = {**(prefs or {}), "explanation_style": "analogy"}
    if "公式" in text or "formula" in lower:
        prefs = {**(prefs or {}), "explanation_style": "formula"}
    prefer_match = re.search(
        r"(?:prefer|喜欢|偏好)\s*[:：]?\s*(.+)$",
        text,
        flags=re.IGNORECASE,
    )
    if prefer_match:
        prefs = {
            **(prefs or {}),
            "stated_preference": prefer_match.group(1).strip()[:120],
        }

    notes: str | None = None
    if tech or prefs or dial:
        notes = text[:160]

    draft = SuggestedProfileUpdates(
        tech_basics=tech,
        preferences=prefs,
        socratic_dial_base=dial,
        notes=notes,
        confidence=0.7 if (tech or prefs or dial) else None,
        schema_version=SCHEMA_VERSION,
    )
    if not has_structured_draft(draft):
        return None
    return draft
