"""LLM adapters (T4.1 Fake / Recorded)."""

from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.recorded_model import RecordedModelGateway

__all__ = ["FakeModelGateway", "RecordedModelGateway"]
