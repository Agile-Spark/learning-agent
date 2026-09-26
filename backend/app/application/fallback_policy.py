"""Explicit fallback and repair policy resolution."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from app.ports.model_gateway import ModelRequest
from app.ports.model_transport import DispatchState


class FallbackAction(StrEnum):
    NONE = "none"
    REPAIR = "repair"
    MODEL_FALLBACK = "model_fallback"


@dataclass(frozen=True, slots=True)
class FallbackPolicy:
    """Allow-list for one explicitly referenced recovery policy."""

    ref: str
    repair_error_codes: frozenset[str] = frozenset()
    model_fallback_error_codes: frozenset[str] = frozenset()
    max_attempts: int = 1
    counts_toward_budget: bool = True


@dataclass(frozen=True, slots=True)
class FallbackDecision:
    action: FallbackAction
    policy_ref: str | None
    reason: str
    counts_toward_budget: bool = True


class UnknownFallbackPolicy(ValueError):
    """Raised when a request references a policy that is not registered."""


class FallbackPolicyResolver:
    """Resolve recovery actions without inferring them from environment config."""

    def __init__(self, policies: Mapping[str, FallbackPolicy] | None = None) -> None:
        self._policies = dict(policies or {})

    def resolve(
        self,
        request: ModelRequest,
        *,
        error_code: str,
        dispatch_state: DispatchState,
        attempt_count: int,
        prefer_model_fallback: bool = False,
    ) -> FallbackDecision:
        return self.resolve_ref(
            request.fallback_model_policy_ref,
            error_code=error_code,
            dispatch_state=dispatch_state,
            attempt_count=attempt_count,
            prefer_model_fallback=prefer_model_fallback,
        )

    def resolve_ref(
        self,
        ref: str | None,
        *,
        error_code: str,
        dispatch_state: DispatchState,
        attempt_count: int,
        prefer_model_fallback: bool = False,
    ) -> FallbackDecision:
        if not ref:
            return FallbackDecision(
                FallbackAction.NONE,
                None,
                "fallback_policy_not_explicit",
            )
        policy = self._policies.get(ref)
        if policy is None:
            raise UnknownFallbackPolicy(ref)
        if attempt_count >= policy.max_attempts:
            return FallbackDecision(
                FallbackAction.NONE,
                ref,
                "fallback_attempt_limit_reached",
                policy.counts_toward_budget,
            )
        if prefer_model_fallback and error_code in policy.model_fallback_error_codes:
            return FallbackDecision(
                FallbackAction.MODEL_FALLBACK,
                ref,
                "model_fallback_allowed",
                policy.counts_toward_budget,
            )
        if error_code in policy.repair_error_codes:
            return FallbackDecision(
                FallbackAction.REPAIR,
                ref,
                "repair_allowed",
                policy.counts_toward_budget,
            )
        if error_code in policy.model_fallback_error_codes:
            return FallbackDecision(
                FallbackAction.MODEL_FALLBACK,
                ref,
                "model_fallback_allowed",
                policy.counts_toward_budget,
            )
        return FallbackDecision(
            FallbackAction.NONE,
            ref,
            "error_not_allowed_by_policy",
            policy.counts_toward_budget,
        )


DEFAULT_FALLBACK_POLICIES: dict[str, FallbackPolicy] = {
    "structured_output_recovery_v1": FallbackPolicy(
        ref="structured_output_recovery_v1",
        repair_error_codes=frozenset({"MODEL_OUTPUT_INVALID", "MODEL_CONTRACT_MISMATCH"}),
        model_fallback_error_codes=frozenset(
            {"MODEL_OUTPUT_INVALID", "MODEL_FALLBACK_ELIGIBLE"}
        ),
        max_attempts=3,
    ),
}


default_fallback_resolver = FallbackPolicyResolver(DEFAULT_FALLBACK_POLICIES)
