"""ModelGateway factory — assemble Fake / Recorded / live by env (T-AI-1).

Consumers (玄武 T-BE-5):
- ``get_model_gateway()`` for ProfileService / ClassroomGraphOrchestrator DI
- ``reset_model_gateway_for_tests(...)`` in pytest
- **Never** ``live`` missing-config → ``FakeModelGateway()``
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from app.adapters.db.llm_ledger import (
    SqlAlchemyAttemptLedger,
    SqlAlchemyBudgetLedger,
    SqlAlchemyCapabilitySnapshotStore,
)
from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.litellm_transport import LiteLLMTransport
from app.adapters.llm.recorded_model import RecordedModelGateway
from app.adapters.llm.transport_gateway import TransportModelGateway
from app.application.model_budget import CostRates
from app.core.config import LOCAL_LIKE_ENVS, Settings, get_settings
from app.core.errors import AppError
from app.ports.model_gateway import ModelGateway

GatewayMode = Literal["live", "fake", "recorded"]

_default_gateway: ModelGateway | None = None


def build_model_gateway(
    settings: Settings | None = None,
    *,
    recorded_fixtures: dict[tuple[str, int], dict[str, Any]] | None = None,
) -> ModelGateway:
    """Construct a gateway instance from settings (no process-global cache)."""
    cfg = settings or get_settings()
    mode = cfg.effective_model_gateway_mode
    if mode == "fake":
        return FakeModelGateway()
    if mode == "recorded":
        return RecordedModelGateway(fixtures=recorded_fixtures or {})
    if mode == "live":
        transport = (cfg.model_transport or "litellm").strip().lower()
        if transport != "litellm":
            raise AppError(
                code="MODEL_CONFIG_MISSING",
                message=f"Unsupported MODEL_TRANSPORT={transport!r}",
                status_code=503,
                details={"missing_fields": ["MODEL_TRANSPORT"], "model_transport": transport},
            )
        direct_local_access = (
            cfg.local_direct_model_access
            and cfg.app_env.strip().lower() in LOCAL_LIKE_ENVS
        )
        if cfg.service_name.strip().lower() != "agent_worker" and not direct_local_access:
            raise AppError(
                code="MODEL_GRAY_DISABLED",
                message="LiteLLM transport must run in the agent_worker process",
                status_code=503,
                details={
                    "model_transport": transport,
                    "service_name": cfg.service_name,
                    "local_direct_model_access": cfg.local_direct_model_access,
                },
            )
        if not cfg.litellm_local_model_cost_map:
            raise AppError(
                code="MODEL_GRAY_DISABLED",
                message="LiteLLM remote model cost map is not allowed",
                status_code=503,
                details={"model_transport": transport},
            )
        cost_rates = None
        if (
            cfg.model_prompt_cost_usd_per_1k is not None
            and cfg.model_completion_cost_usd_per_1k is not None
        ):
            cost_rates = CostRates(
                prompt_usd_per_1k=Decimal(str(cfg.model_prompt_cost_usd_per_1k)),
                completion_usd_per_1k=Decimal(str(cfg.model_completion_cost_usd_per_1k)),
            )
        return TransportModelGateway(
            transport=LiteLLMTransport(),
            settings=cfg,
            attempt_ledger=SqlAlchemyAttemptLedger(),
            capability_store=SqlAlchemyCapabilitySnapshotStore(),
            budget_ledger=SqlAlchemyBudgetLedger(),
            cost_rates=cost_rates,
        )
    raise AppError(
        code="MODEL_CONFIG_MISSING",
        message=f"Unknown MODEL_GATEWAY_MODE={mode!r}",
        status_code=503,
        details={"gateway_mode": mode, "missing_fields": ["MODEL_GATEWAY_MODE"]},
    )


def get_model_gateway() -> ModelGateway:
    """Process-default gateway (cached). Prefer inject for tests."""
    global _default_gateway
    if _default_gateway is None:
        _default_gateway = build_model_gateway()
    return _default_gateway


def reset_model_gateway_for_tests(
    gateway: ModelGateway | None = None,
) -> ModelGateway:
    """Replace or clear the cached gateway (tests). None → rebuild from settings."""
    global _default_gateway
    close_model_gateway()
    if gateway is not None:
        _default_gateway = gateway
    else:
        _default_gateway = build_model_gateway()
    return _default_gateway


def clear_model_gateway_cache() -> None:
    """Close and drop cached instance so the next access rebuilds it."""
    close_model_gateway()


def close_model_gateway() -> None:
    """Close the cached gateway transport and release its client resources."""
    global _default_gateway
    gateway = _default_gateway
    _default_gateway = None
    if gateway is None:
        return
    close = getattr(gateway, "close", None)
    if callable(close):
        close()
