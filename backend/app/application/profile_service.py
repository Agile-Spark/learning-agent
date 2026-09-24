"""Learner profile use cases (T1.2 / MVP-5.1 T-BE-5): role gate + Gateway chat."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from typing import Any, Literal

from app.adapters.llm.wiring import build_profile_chat_request, resolve_gateway
from app.contracts.model_outputs import ProfileChatReplyV1, ProfileSummaryV1
from app.core.data_rights import assert_user_writes_allowed
from app.core.errors import AppError
from app.core.profiles import ProfileRecord, ProfileStore, get_profile_store
from app.domain.profile.suggested_updates import (
    build_pending_profile_draft,
    has_structured_draft,
    merge_suggested_into_authoritative,
    parse_suggested_profile_updates,
    read_pending_profile_draft,
)

ProfilePreset = Literal[
    "ai_developer",
    "backend_developer",
    "frontend_developer",
    "custom",
]

PRESET_LABELS: dict[str, str] = {
    "ai_developer": "AI 开发者",
    "backend_developer": "后端开发者",
    "frontend_developer": "前端开发者",
    "custom": "自定义角色",
}

VALID_PRESETS: frozenset[str] = frozenset(PRESET_LABELS)

# Minimal sensitive-token stub (灵枢 §2.2 ROLE-SENS); replaceable later via config.
_SENSITIVE_LABEL_TOKENS: frozenset[str] = frozenset(
    {
        "自杀",
        "自残",
        "色情",
        "仇恨",
        "恐怖主义",
    }
)

BUDGET_ROLE_PROFILE_CHAT = "profile_chat"
CONFIRM_ROUTE = "POST /me/profile/confirm"

# Process-local idempotency for confirm (aligned with single-process Memory profile).
_confirm_idempotency: dict[tuple[str, str], dict[str, Any]] = {}


@dataclass(frozen=True, slots=True)
class ChatTurnResult:
    user_message: str
    assistant_message: str
    profile: ProfileRecord
    model_policy_ref: str
    budget_role: str = BUDGET_ROLE_PROFILE_CHAT
    gateway_role: str = "profile_chat"
    suggested_profile_updates: dict[str, Any] | None = None
    pending_draft: dict[str, Any] | None = None
    prompt_ref: str = "profile_chat@0.3.0"


@dataclass(frozen=True, slots=True)
class ConfirmResult:
    profile: ProfileRecord
    confirmed: bool = True


@dataclass(frozen=True, slots=True)
class RegenerateResult:
    profile: ProfileRecord
    job_id: str
    status: Literal["completed"] = "completed"


def role_required() -> AppError:
    return AppError(
        code="ROLE_REQUIRED",
        message="Select a learner role before profile chat or regenerate",
        status_code=422,
        details={"field": "role"},
    )


class ProfileService:
    """Application service for learner profile mutations and reads."""

    def __init__(self, store: ProfileStore | None = None) -> None:
        self._store_override = store

    @property
    def _store(self) -> ProfileStore:
        return (
            self._store_override if self._store_override is not None else get_profile_store()
        )

    def get_profile(self, user_id: str) -> ProfileRecord:
        return self._store.get_or_empty(user_id)

    def set_role(
        self,
        user_id: str,
        *,
        preset: str,
        custom_label: str | None = None,
    ) -> ProfileRecord:
        assert_user_writes_allowed(user_id)
        if preset not in VALID_PRESETS:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Invalid role preset",
                status_code=400,
                details={"preset": preset, "allowed": sorted(VALID_PRESETS)},
            )

        label: str | None = None
        if preset == "custom":
            cleaned = (custom_label or "").strip()
            if not cleaned:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="custom_label is required when preset is custom",
                    status_code=400,
                    details={"field": "custom_label"},
                )
            if any(ch in cleaned for ch in ("\n", "\r", "\t")):
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="custom_label must not contain control characters",
                    status_code=400,
                    details={"field": "custom_label"},
                )
            if len(cleaned) < 2 or len(cleaned) > 40:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="custom_label must be 2–40 characters after trim",
                    status_code=400,
                    details={"field": "custom_label", "min_length": 2, "max_length": 40},
                )
            lowered = cleaned.lower()
            hit = next(
                (
                    tok
                    for tok in _SENSITIVE_LABEL_TOKENS
                    if tok.lower() in lowered or tok in cleaned
                ),
                None,
            )
            if hit is not None:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="custom_label failed content policy",
                    status_code=400,
                    details={"field": "custom_label", "reason": "sensitive_token"},
                )
            label = cleaned
        elif custom_label is not None and custom_label.strip():
            raise AppError(
                code="VALIDATION_ERROR",
                message="custom_label is only allowed when preset is custom",
                status_code=400,
                details={"field": "custom_label"},
            )

        record = self._store.get_or_empty(user_id)
        record.role = preset
        record.custom_label = label
        record.profile_version += 1
        record.profile_json = {
            **record.profile_json,
            "preset": preset,
            "role_label": label or PRESET_LABELS[preset],
        }
        if label is None:
            record.profile_json.pop("custom_label", None)
        else:
            record.profile_json["custom_label"] = label
        return self._store.put(record)

    def append_chat_turn(self, user_id: str, message: str) -> ChatTurnResult:
        assert_user_writes_allowed(user_id)
        text = message.strip()
        if not text:
            raise AppError(
                code="VALIDATION_ERROR",
                message="message must not be empty",
                status_code=400,
                details={"field": "message"},
            )

        record = self._store.get_or_empty(user_id)
        if not record.role:
            raise role_required()

        role_label = (
            record.custom_label
            or PRESET_LABELS.get(record.role, record.role)
        )
        learner_summary: dict[str, Any] = {
            "preset": record.role,
            "role_label": role_label,
            "tech_basics": dict(record.tech_basics),
            "preferences": dict(record.preferences),
            "profile_version": record.profile_version,
        }
        recent = [
            {
                "user_message": str(t.get("user_message") or ""),
                "assistant_message": str(t.get("assistant_message") or ""),
            }
            for t in record.chat_turns[-6:]
        ]
        # Gateway call is outside any DB transaction (architecture 07).
        request = build_profile_chat_request(
            user_message=text,
            learner_summary=learner_summary,
            recent_turns_truncated=recent,
        )
        from app.application.generation_gate import GenerationCancelled, raise_if_cancelled
        from app.application.visible_stream import consume_model

        try:
            response = consume_model(resolve_gateway(), request)
        except GenerationCancelled:
            raise
        reply = ProfileChatReplyV1.model_validate(response.structured)
        assistant = reply.assistant_message.strip()
        if not assistant:
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="Profile chat model returned an empty assistant message",
                status_code=502,
            )
        policy_ref = request.model_policy_ref
        prompt = request.prompt_ref
        prompt_label = f"{prompt.id}@{prompt.version}"

        turn_id = f"pturn_{secrets.token_urlsafe(8)}"
        suggested = parse_suggested_profile_updates(
            reply.suggested_profile_updates.model_dump(mode="python")
            if reply.suggested_profile_updates is not None
            else None
        )
        pending_public: dict[str, Any] | None = None
        if suggested is not None and has_structured_draft(suggested):
            pending = build_pending_profile_draft(
                source_turn_id=turn_id,
                suggested=suggested,
            )
            record.profile_json = {
                **record.profile_json,
                "pending_profile_draft": pending.to_dict(),
            }
            pending_public = pending.public_summary()
        else:
            # Invalid / null structure → clear stale draft so CTA stays honest.
            if "pending_profile_draft" in record.profile_json:
                record.profile_json = {
                    **record.profile_json,
                    "pending_profile_draft": None,
                }
            pending_public = {
                "has_structure": False,
                "notes": None,
                "source_turn_id": turn_id,
            }

        record.chat_turns.append(
            {
                "turn_id": turn_id,
                "user_message": text,
                "assistant_message": assistant,
            }
        )
        record.profile_json = {
            **record.profile_json,
            "chat_turn_count": len(record.chat_turns),
            "last_user_message_preview": text[:80],
        }
        # A1: heuristic silent merge remains enabled (QD-6A); not confirm-finalize.
        raise_if_cancelled()
        self._merge_simple_fields(record, text)
        record.profile_version += 1
        stored = self._store.put(record)
        return ChatTurnResult(
            user_message=text,
            assistant_message=assistant,
            profile=stored,
            model_policy_ref=policy_ref,
            suggested_profile_updates=(
                suggested.to_dict() if suggested is not None else None
            ),
            pending_draft=pending_public,
            prompt_ref=prompt_label,
        )

    def regenerate(self, user_id: str, *, locale: str | None = None) -> RegenerateResult:
        """Rewrite the summary only. Failure leaves the profile unchanged."""
        assert_user_writes_allowed(user_id)
        record = self._store.get_or_empty(user_id)
        if not record.role:
            raise role_required()
        loc = (locale or "").strip().lower()
        if loc not in {"zh", "en"}:
            raise AppError(
                code="VALIDATION_ERROR",
                message="locale must be zh or en",
                status_code=400,
                details={"field": "locale"},
            )
        role_label = record.custom_label or PRESET_LABELS.get(record.role, record.role)
        from app.application.model_call import call_json_role
        from app.contracts.model_outputs import ContractRef

        summary_result = call_json_role(
            role="profile_summary",
            context={
                "trusted": {"locale": loc},
                "untrusted": {
                    "profile": {
                        "role": record.role,
                        "role_label": role_label,
                        "tech_basics": record.tech_basics,
                        "preferences": record.preferences,
                        "recent_chat": record.chat_turns[-8:],
                    }
                },
            },
            parse=ProfileSummaryV1.model_validate,
            contract_ref=ContractRef(id="ProfileSummary", version="1"),
            timeout_ms=20_000,
            max_output_tokens=512,
        )
        if summary_result.locale != loc:
            raise AppError(
                code="MODEL_OUTPUT_REJECTED",
                message="Profile summary locale did not match the request",
                status_code=502,
                details={"reason": "locale"},
            )
        summary = summary_result.summary
        from app.application.generation_gate import raise_if_cancelled

        raise_if_cancelled()
        record.profile_json = {
            **record.profile_json,
            "preset": record.role,
            "role_label": role_label,
            "summary": summary,
            "summary_locale": loc,
        }
        if record.custom_label:
            record.profile_json["custom_label"] = record.custom_label
        record.profile_version += 1
        stored = self._store.put(record)
        job_id = f"job_profile_{secrets.token_urlsafe(10)}"
        return RegenerateResult(profile=stored, job_id=job_id, status="completed")

    def confirm_profile(
        self,
        user_id: str,
        *,
        idempotency_key: str,
        expected_profile_version: int | None = None,
    ) -> ConfirmResult:
        """Merge pending structured draft into authoritative profile (N-02)."""
        assert_user_writes_allowed(user_id)
        key = (idempotency_key or "").strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )

        cached = _confirm_idempotency.get((user_id, key))
        if cached is not None:
            if cached.get("route") != CONFIRM_ROUTE:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key already used for a different operation",
                    status_code=409,
                    details={"key": key},
                )
            expected = cached.get("expected_profile_version")
            if expected != expected_profile_version:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with a different request body",
                    status_code=409,
                    details={"key": key},
                )
            record = self._store.get_or_empty(user_id)
            return ConfirmResult(profile=record, confirmed=True)

        record = self._store.get_or_empty(user_id)
        if not record.role:
            raise role_required()

        if (
            expected_profile_version is not None
            and expected_profile_version != record.profile_version
        ):
            raise AppError(
                code="VERSION_CONFLICT",
                message="expected_profile_version does not match current profile",
                status_code=409,
                details={
                    "expected": expected_profile_version,
                    "actual": record.profile_version,
                },
            )

        pending = read_pending_profile_draft(record.profile_json)
        if pending is None or not pending.has_structure:
            raise AppError(
                code="NO_STRUCTURED_DRAFT",
                message="No structured profile draft available to confirm",
                status_code=422,
                details={"field": "pending_profile_draft"},
            )

        merged = merge_suggested_into_authoritative(
            tech_basics=record.tech_basics,
            preferences=record.preferences,
            socratic_dial_base=record.socratic_dial_base,
            profile_json=record.profile_json,
            draft=pending.suggested_profile_updates,
        )
        record.tech_basics = merged.tech_basics
        record.preferences = merged.preferences
        record.socratic_dial_base = merged.socratic_dial_base
        record.profile_json = merged.profile_json_patch
        record.profile_version += 1
        stored = self._store.put(record)
        _confirm_idempotency[(user_id, key)] = {
            "route": CONFIRM_ROUTE,
            "expected_profile_version": expected_profile_version,
            "profile_version": stored.profile_version,
        }
        return ConfirmResult(profile=stored, confirmed=True)

    @staticmethod
    def _merge_simple_fields(record: ProfileRecord, message: str) -> None:
        """Best-effort keyword merge into profile_json / preferences (mock only)."""
        lower = message.lower()
        stacks = {
            "python": "python",
            "typescript": "typescript",
            "javascript": "javascript",
            "react": "react",
            "fastapi": "fastapi",
            "langgraph": "langgraph",
            "rust": "rust",
            "go": "go",
        }
        found = [name for key, name in stacks.items() if key in lower]
        if found:
            basics = dict(record.tech_basics)
            existing = basics.get("mentioned_stacks")
            prior: list[str] = list(existing) if isinstance(existing, list) else []
            for name in found:
                if name not in prior:
                    prior.append(name)
            basics["mentioned_stacks"] = prior
            record.tech_basics = basics
            record.profile_json = {
                **record.profile_json,
                "tech_basics": basics,
            }

        prefer_match = re.search(
            r"(?:prefer|喜欢|偏好)\s*[:：]?\s*(.+)$",
            message,
            flags=re.IGNORECASE,
        )
        if prefer_match:
            prefs = dict(record.preferences)
            prefs["stated_preference"] = prefer_match.group(1).strip()[:120]
            record.preferences = prefs
            record.profile_json = {
                **record.profile_json,
                "preferences": prefs,
            }


def get_profile_service() -> ProfileService:
    return ProfileService()


def profile_to_response_dict(record: ProfileRecord) -> dict[str, Any]:
    """Map store record to ProfileResponse fields (role remains preset code)."""
    pending = read_pending_profile_draft(record.profile_json)
    pending_public = pending.public_summary() if pending is not None else {
        "has_structure": False,
        "notes": None,
        "source_turn_id": None,
    }
    return {
        "user_id": record.user_id,
        "role": record.role,
        "tech_basics": dict(record.tech_basics),
        "preferences": dict(record.preferences),
        "socratic_dial_base": record.socratic_dial_base,
        "profile_version": record.profile_version,
        "profile_json": dict(record.profile_json),
        "pending_draft": pending_public,
    }
