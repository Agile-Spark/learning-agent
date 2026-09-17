"""ModelGateway factory — assemble Fake / Recorded / live by env (T-AI-1).

Consumers (玄武 T-BE-5):
- ``get_model_gateway()`` for ProfileService / ClassroomGraphOrchestrator DI
- ``reset_model_gateway_for_tests(...)`` in pytest
- **Never** ``live`` missing-config → ``FakeModelGateway()``
"""

from __future__ import annotations

from typing import Any, Literal

from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.openai_compatible import OpenAICompatibleModelGateway
from app.adapters.llm.recorded_model import RecordedModelGateway
from app.core.config import Settings, get_settings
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
        provider = (cfg.model_provider or "openai_compatible").strip().lower()
        if provider != "openai_compatible":
            raise AppError(
                code="MODEL_CONFIG_MISSING",
                message=f"Unsupported MODEL_PROVIDER={provider!r}; "
                "only openai_compatible is supported in MVP-5.1",
                status_code=503,
                details={
                    "missing_fields": ["MODEL_PROVIDER"],
                    "gateway_mode": "live",
                    "provider": provider,
                },
            )
        # Lazy: missing key fails on complete(), not at factory time.
        return OpenAICompatibleModelGateway(settings=cfg)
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
    if gateway is not None:
        _default_gateway = gateway
    else:
        _default_gateway = build_model_gateway()
    return _default_gateway


def clear_model_gateway_cache() -> None:
    """Drop cached instance so next ``get_model_gateway`` rebuilds."""
    global _default_gateway
    _default_gateway = None
