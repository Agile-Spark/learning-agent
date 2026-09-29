"""MVP-5.2 T-AI-5201 / T-AI-5202: teaching_reply context + profile draft schema."""

from __future__ import annotations

from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.prompt_registry import prompt_ref_for, system_prompt_for
from app.domain.classroom.models import LearningEvent, utc_now
from app.domain.classroom.reply_context import (
    DEFAULT_RECENT_TURNS_WINDOW,
    assemble_reply_context,
    pair_recent_turns,
)
from app.domain.profile.suggested_updates import (
    SCHEMA_VERSION,
    SuggestedProfileUpdates,
    fake_extract_suggested_updates,
    has_structured_draft,
    merge_suggested_into_authoritative,
    parse_suggested_profile_updates,
)
from app.ports.model_gateway import ModelRequest


def _evt(etype: str, text: str, eid: str) -> LearningEvent:
    return LearningEvent(
        id=eid,
        thread_id="thr_t",
        event_type=etype,
        payload={"text": text},
        created_at=utc_now(),
    )


def test_prompt_versions_bumped_to_0_3_0() -> None:
    assert prompt_ref_for("teaching_reply").version == "0.4.1"
    assert prompt_ref_for("profile_chat").version == "0.3.0"
    assert "untrusted_user.message" in system_prompt_for("teaching_reply")
    assert "不得增加 untrusted_user_message" in system_prompt_for("teaching_reply")
    assert "recent_turns_truncated" in system_prompt_for("teaching_reply")
    assert "suggested_profile_updates" in system_prompt_for("profile_chat")


def test_trc01_current_message_required_and_no_b2_without_history() -> None:
    assembled = assemble_reply_context(
        user_message="用清单讲注意力",
        recent_turns=[],
    )
    assert assembled.user_message == "用清单讲注意力"
    assert assembled.recent_turns_truncated == []
    assert assembled.meta.recent_turns_truncated_applied is False
    assert assembled.meta.context_used is False


def test_trc04_window_excludes_marker_old() -> None:
    events: list[LearningEvent] = []
    for i in range(8):
        marker = "MARKER_OLD" if i == 0 else f"tok_{i}"
        events.append(_evt("user_message", f"user {marker}", f"u{i}"))
        events.append(_evt("assistant_message", f"asst {i}", f"a{i}"))
    events.append(_evt("user_message", "本轮必留关键词 CURRENT_ONLY", "ucur"))
    assembled = assemble_reply_context(
        user_message="本轮必留关键词 CURRENT_ONLY",
        events=events,
    )
    blob = str(assembled.recent_turns_truncated)
    assert "MARKER_OLD" not in blob
    assert assembled.meta.recent_turns_injected == DEFAULT_RECENT_TURNS_WINDOW
    assert assembled.meta.recent_turns_truncated_applied is True
    assert all(
        "CURRENT_ONLY" not in t.get("user_message", "")
        for t in assembled.recent_turns_truncated
    )


def test_trc05_assembly_failed_degrades() -> None:
    assembled = assemble_reply_context(
        user_message="仍然要回答本轮",
        assembly_failed=True,
        degrade_reason="boom",
    )
    assert assembled.recent_turns_truncated == []
    assert assembled.meta.degraded is True
    assert assembled.meta.recent_turns_truncated_applied is False
    assert assembled.user_message == "仍然要回答本轮"


def test_pair_recent_turns_api() -> None:
    events = [
        _evt("assistant_message", "opening", "e0"),
        _evt("user_message", "first", "e1"),
        _evt("assistant_message", "reply1", "e2"),
        _evt("user_message", "current", "e3"),
    ]
    pairs = pair_recent_turns(events, window=6)
    assert len(pairs) == 1
    assert pairs[0]["user_message"] == "first"


def test_pc_d1_01_structured_draft_from_fake() -> None:
    gw = FakeModelGateway()
    resp = gw.complete(
        ModelRequest(
            role="profile_chat",
            prompt_ref=prompt_ref_for("profile_chat"),
            context={
                "untrusted_user": {
                    "message": "我用 Python + 喜欢苏格拉底式提问"
                },
                "learner_summary": {"role_label": "后端开发者"},
            },
            model_policy_ref="profile_chat_v0_fake",
        )
    )
    draft = parse_suggested_profile_updates(
        resp.structured.get("suggested_profile_updates")
    )
    assert draft is not None
    assert has_structured_draft(draft)
    assert draft.tech_basics is not None
    assert "python" in str(draft.tech_basics).lower()


def test_pc_d1_02_greeting_has_no_structure() -> None:
    assert fake_extract_suggested_updates("你好") is None
    gw = FakeModelGateway()
    resp = gw.complete(
        ModelRequest(
            role="profile_chat",
            prompt_ref=prompt_ref_for("profile_chat"),
            context={"untrusted_user": {"message": "你好"}},
            model_policy_ref="profile_chat_v0_fake",
        )
    )
    assert resp.structured.get("suggested_profile_updates") is None


def test_parse_rejects_secret_keys() -> None:
    bad = {
        "tech_basics": {"api_key": "sk-leak"},
        "notes": "x",
        "schema_version": SCHEMA_VERSION,
    }
    assert parse_suggested_profile_updates(bad) is None


def test_confirm_merge_semantics_null_keeps_authority() -> None:
    draft = SuggestedProfileUpdates(
        tech_basics={"primary": "python"},
        preferences=None,
        socratic_dial_base="hint",
        notes="短摘要",
        confidence=0.8,
    )
    merged = merge_suggested_into_authoritative(
        tech_basics={"primary": "go"},
        preferences={"stated_preference": "keep-me"},
        socratic_dial_base="explain",
        profile_json={"summary": "old", "pending_profile_draft": {"x": 1}},
        draft=draft,
    )
    assert merged.tech_basics["primary"] == "python"
    assert merged.preferences["stated_preference"] == "keep-me"
    assert merged.socratic_dial_base == "hint"
    assert merged.profile_json_patch["summary"] == "短摘要"
    assert merged.profile_json_patch["pending_profile_draft"] is None
