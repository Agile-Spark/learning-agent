from __future__ import annotations

import pytest

from app.application.fallback_policy import (
    FallbackAction,
    FallbackPolicy,
    FallbackPolicyResolver,
    UnknownFallbackPolicy,
)
from app.ports.model_gateway import ModelRequest, PromptRef
from app.ports.model_transport import DispatchState


def _request(policy_ref: str | None) -> ModelRequest:
    return ModelRequest(
        role="diagnostic_followup",
        prompt_ref=PromptRef(id="diagnostic_followup", version="0.1.0"),
        fallback_model_policy_ref=policy_ref,
    )


def test_fallback_requires_explicit_policy_reference() -> None:
    resolver = FallbackPolicyResolver(
        {
            "recovery": FallbackPolicy(
                ref="recovery",
                model_fallback_error_codes=frozenset({"MODEL_OUTPUT_INVALID"}),
            )
        }
    )

    decision = resolver.resolve(
        _request(None),
        error_code="MODEL_OUTPUT_INVALID",
        dispatch_state=DispatchState.COMPLETED,
        attempt_count=1,
    )

    assert decision.action is FallbackAction.NONE
    assert decision.reason == "fallback_policy_not_explicit"


def test_model_fallback_requires_explicit_policy_and_counts_budget() -> None:
    resolver = FallbackPolicyResolver(
        {
            "recovery": FallbackPolicy(
                ref="recovery",
                model_fallback_error_codes=frozenset({"MODEL_OUTPUT_INVALID"}),
            )
        }
    )

    decision = resolver.resolve(
        _request("recovery"),
        error_code="MODEL_OUTPUT_INVALID",
        dispatch_state=DispatchState.COMPLETED,
        attempt_count=0,
        prefer_model_fallback=True,
    )

    assert decision.action is FallbackAction.MODEL_FALLBACK
    assert decision.counts_toward_budget is True


def test_unknown_policy_is_rejected() -> None:
    with pytest.raises(UnknownFallbackPolicy):
        FallbackPolicyResolver().resolve(
            _request("missing"),
            error_code="MODEL_OUTPUT_INVALID",
            dispatch_state=DispatchState.COMPLETED,
            attempt_count=0,
        )
