"""Shared pytest fixtures — force Fake ModelGateway for CI/local pytest (T-AI-1)."""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest

# Must run before Settings / factory import side effects in collected tests.
# Local `.env` may set MODEL_GATEWAY_MODE=live; tests must never hit a real provider.
os.environ["MODEL_GATEWAY_MODE"] = "fake"
# Force test env so L1 secret-matrix gates and dotenv loading stay decoupled
# from a developer's shell APP_ENV / Compose secrets.
os.environ["APP_ENV"] = "test"
os.environ["PERSISTENCE_STRICT"] = "false"
# Product default is e2b and fail-closed. These tests assert rule outcomes,
# not isolated execution. Mock here is a fixture only, not the dogfood default.
os.environ["SANDBOX_BACKEND"] = "mock"
# Avoid coupling unit tests to a developer’s local Compose URLs.
os.environ.pop("REDIS_URL", None)
os.environ.pop("DATABASE_URL", None)
# L1 matrix: even if host .env leaked keys into the process, Settings under
# APP_ENV=test skips file load; also clear vendor keys so APP_ENV=local
# sub-tests that rebuild Settings do not trip create_app gates.
os.environ.pop("MODEL_API_KEY", None)
os.environ.pop("E2B_API_KEY", None)
# Allow fixture create_app(APP_ENV=development) without tripping L1 on host .env.
os.environ["LA_SKIP_SECRET_MATRIX"] = "1"


@pytest.fixture(autouse=True)
def _reset_model_gateway_cache() -> Generator[None, None, None]:
    from app.adapters.llm.factory import clear_model_gateway_cache
    from app.core.config import get_settings

    get_settings.cache_clear()
    clear_model_gateway_cache()
    yield
    get_settings.cache_clear()
    clear_model_gateway_cache()
