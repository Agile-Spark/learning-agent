"""DI wiring helpers + cutover contract for 玄武 T-BE-5 (T-AI-1).

ProfileService / ClassroomService are wired to get_model_gateway() via helpers below.
"""

from __future__ import annotations

from typing import Any

from app.adapters.llm.factory import get_model_gateway
from app.adapters.llm.prompt_registry import (
    GatewayMode,
    policy_ref_for,
    prompt_ref_for,
)
from app.contracts.model_outputs import ContractRef
from app.core.config import Settings, get_settings
from app.ports.model_gateway import ModelGateway, ModelRequest

# --- Cutover checklist (T-BE-5) ------------------------------------------------
#
# | Call site                         | Status                                   |
# |-----------------------------------|------------------------------------------|
# | get_model_gateway()               | DONE                                     |
# | ClassroomGraphOrchestrator        | DONE (factory default)                   |
# | ProfileService.append_chat_turn   | DONE (build_profile_chat_request)        |
# | teaching_decision / teaching_reply| DONE (teaching_policy_ref)               |
# | Judge / sandbox / diagnostic bank | OUT OF SCOPE                             |
#

PROFILE_CHAT_SURFACE = "profile_chat"
CLASSROOM_SURFACE = "classroom"


def resolve_gateway(settings: Settings | None = None) -> ModelGateway:
    """Preferred entry for application DI (alias of get_model_gateway)."""
    _ = settings  # reserved: future per-settings cache key
    return get_model_gateway()


def build_profile_chat_request(
    *,
    user_message: str,
    learner_summary: dict[str, Any] | None,
    recent_turns_truncated: list[dict[str, Any]] | None = None,
    settings: Settings | None = None,
) -> ModelRequest:
    """Assemble ModelRequest for画像 Chat — 玄武挂到 ProfileService."""
    cfg = settings or get_settings()
    mode: GatewayMode = cfg.effective_model_gateway_mode
    role = "profile_chat"
    policy_mode: GatewayMode = "fake" if mode == "recorded" else mode
    return ModelRequest(
        role=role,
        prompt_ref=prompt_ref_for(role),
        context={
            "learner_summary": learner_summary,
            "untrusted_user": {"message": user_message},
            "recent_turns_truncated": list(recent_turns_truncated or []),
        },
        model_policy_ref=policy_ref_for(role, policy_mode),
        timeout_ms=cfg.model_timeout_ms_for_role(role),
        max_output_tokens=cfg.model_max_output_tokens,
        max_retries=cfg.model_max_retries if mode == "live" else 0,
        fallback_model_policy_ref=None,
        max_cost_usd_per_request=cfg.model_max_cost_usd_per_request,
        output_contract_ref=ContractRef(id="ProfileChatReply", version="1"),
        streaming_mode="validated_projection",
    )


def teaching_policy_ref(role: str, settings: Settings | None = None) -> str:
    """Policy ref for classroom decide/reply based on current MODE."""
    cfg = settings or get_settings()
    mode: GatewayMode = cfg.effective_model_gateway_mode
    gate_mode: GatewayMode = "fake" if mode == "recorded" else mode
    return policy_ref_for(role, gate_mode)


# Explicit wiring points for code search / 玄武 checklist.
WIRING_POINTS: dict[str, str] = {
    "factory": "app.adapters.llm.factory.get_model_gateway",
    "orchestrator_ctor": (
        "app.adapters.langgraph.orchestrator.ClassroomGraphOrchestrator.__init__"
    ),
    "orchestrator_getter": (
        "app.adapters.langgraph.orchestrator.get_graph_orchestrator"
    ),
    "profile_chat": "app.application.profile_service.ProfileService.append_chat_turn",
    "classroom_decide_policy": (
        "app.application.classroom_service (model_policy_ref teaching_decision)"
    ),
    "classroom_reply_policy": (
        "app.application.classroom_service (model_policy_ref teaching_reply)"
    ),
    "out_of_scope_judge": "app.domain.assessment.judge / FakeModelGateway.judge",
}
