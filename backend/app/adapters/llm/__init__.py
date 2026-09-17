"""LLM adapters (Fake / Recorded / OpenAI-compatible live)."""

from app.adapters.llm.factory import (
    build_model_gateway,
    clear_model_gateway_cache,
    get_model_gateway,
    reset_model_gateway_for_tests,
)
from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.openai_compatible import OpenAICompatibleModelGateway
from app.adapters.llm.recorded_model import RecordedModelGateway

__all__ = [
    "FakeModelGateway",
    "RecordedModelGateway",
    "OpenAICompatibleModelGateway",
    "build_model_gateway",
    "get_model_gateway",
    "reset_model_gateway_for_tests",
    "clear_model_gateway_cache",
]
