"""Read-only checks for LiteLLM local dev switch readiness."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from app.core.config import Settings, is_placeholder_secret
from app.ports.model_capabilities import CapabilitySnapshot, endpoint_fingerprint

ReadinessStatus = Literal["passed", "failed"]


@dataclass(frozen=True, slots=True)
class ReadinessCheck:
    name: str
    status: ReadinessStatus
    reason: str


def evaluate_litellm_readiness(
    settings: Settings,
    snapshot: CapabilitySnapshot | None,
    *,
    evidence_version: str = "probe-v1",
    now: datetime | None = None,
) -> tuple[ReadinessCheck, ...]:
    """Evaluate gray prerequisites without making a provider or database call."""

    checks: list[ReadinessCheck] = []
    checks.append(
        _check(
            "gateway_mode",
            settings.effective_model_gateway_mode == "live",
            "gateway must use live mode",
        )
    )
    checks.append(
        _check(
            "transport_selector",
            settings.model_transport.strip().lower() == "litellm",
            "MODEL_TRANSPORT must be litellm",
        )
    )
    checks.append(
        _check(
            "process_boundary",
            settings.service_name.strip().lower() == "agent_worker",
            "LiteLLM gray must run in the agent_worker process",
        )
    )
    checks.append(
        _check(
            "local_cost_map",
            settings.litellm_local_model_cost_map,
            "LITELLM_LOCAL_MODEL_COST_MAP must be true",
        )
    )
    checks.append(
        _check(
            "provider_configuration",
            bool(settings.model_provider.strip())
            and bool(settings.model_name_for_role("profile_chat"))
            and bool(settings.model_api_key)
            and not is_placeholder_secret(settings.model_api_key or ""),
            "provider, model and non-placeholder API key are required",
        )
    )
    checks.append(
        _check(
            "database_configuration",
            bool(settings.database_url and settings.database_url.strip()),
            "DATABASE_URL is required for durable gray ledgers",
        )
    )
    checks.append(
        _check(
            "persistence_strict",
            settings.is_persistence_strict,
            "PERSISTENCE_STRICT must be true for gray ledgers",
        )
    )
    checks.append(
        _check(
            "cost_rates",
            settings.model_prompt_cost_usd_per_1k is not None
            and settings.model_completion_cost_usd_per_1k is not None,
            "prompt and completion token rates are required",
        )
    )
    checks.extend(
        _snapshot_checks(
            settings,
            snapshot,
            evidence_version=evidence_version,
            now=now,
        )
    )
    return tuple(checks)


def _snapshot_checks(
    settings: Settings,
    snapshot: CapabilitySnapshot | None,
    *,
    evidence_version: str,
    now: datetime | None,
) -> tuple[ReadinessCheck, ...]:
    if snapshot is None:
        return (ReadinessCheck("capability_snapshot", "failed", "snapshot is missing"),)

    current = now or datetime.now(UTC)
    expected_model = settings.model_name_for_role("profile_chat")
    checks = [
        _check(
            "capability_probe_status",
            snapshot.probe_status == "accepted",
            "snapshot probe status must be accepted",
        ),
        _check(
            "capability_evidence_version",
            snapshot.evidence_version == evidence_version,
            "snapshot evidence version does not match runtime",
        ),
        _check(
            "capability_freshness",
            snapshot.usable(now=current, expected_evidence_version=evidence_version),
            "snapshot is expired or fail-closed",
        ),
        _check(
            "capability_identity",
            snapshot.provider == settings.model_provider
            and snapshot.model == expected_model
            and snapshot.transport == "litellm"
            and snapshot.endpoint_fingerprint
            == endpoint_fingerprint(settings.model_base_url or "")
            and snapshot.litellm_version != "unknown",
            "snapshot provider, model, endpoint or LiteLLM version does not match",
        ),
        _check(
            "capability_output_enforcement",
            snapshot.capabilities.supports(
                "structured_json", settings.model_output_enforcement
            ),
            "snapshot does not support the configured output enforcement",
        ),
    ]
    return tuple(checks)


def _check(name: str, passed: bool, failure_reason: str) -> ReadinessCheck:
    return ReadinessCheck(
        name,
        "passed" if passed else "failed",
        "ok" if passed else failure_reason,
    )
