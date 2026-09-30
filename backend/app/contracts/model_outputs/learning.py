"""Structured MVP-5.9 learning feedback contracts."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class SelfCheckGenerateV1(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[str] = Field(min_length=1, max_length=10)


class LearningFeedbackV1(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=500)
    next_step: str = Field(min_length=1, max_length=300)
