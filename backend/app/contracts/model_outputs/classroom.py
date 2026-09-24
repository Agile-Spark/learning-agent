"""Classroom teaching model output contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TeachingDecisionV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision_id: str = Field(min_length=1, max_length=128)
    action: str = Field(min_length=1, max_length=64)
    script_level: Literal["L0", "L1", "L2", "L3", "L4"]
    intensity: Literal["explain", "hint", "challenge"]
    dial: float = Field(ge=0.0, le=1.0)
    reason_codes: list[str] = Field(default_factory=list, max_length=32)
    proposed_transition: str | None = Field(default=None, max_length=64)
    assessment_needed: bool = False

    @model_validator(mode="after")
    def intensity_matches_dial(self) -> TeachingDecisionV1:
        expected = {"explain": 0.0, "hint": 0.5, "challenge": 1.0}[self.intensity]
        if abs(self.dial - expected) > 1e-9:
            raise ValueError("dial must match intensity")
        return self


class TeachingReplyV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    assistant_message: str = Field(min_length=1, max_length=12_000)
    content_format: Literal["text/plain"]
    grounded_node_id: str = Field(max_length=128)
    committed_intensity: Literal["explain", "hint", "challenge"] | None = None
    committed_dial: float | None = Field(default=None, ge=0.0, le=1.0)
    committed_proposed_transition: str | None = Field(default=None, max_length=64)
