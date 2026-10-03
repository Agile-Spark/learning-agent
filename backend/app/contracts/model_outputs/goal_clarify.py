"""Structured response for the goal creation conversation."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GoalClarifyReplyV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: Literal["GoalClarifyReplyV1"]
    known_facts: dict[str, str] = Field(default_factory=dict, max_length=12)
    missing_fields: list[str] = Field(default_factory=list, max_length=12)
    ready_to_generate: bool
    question: str | None = Field(default=None, max_length=300)
    assistant_message: str = Field(min_length=1, max_length=1200)

    @field_validator("known_facts", mode="before")
    @classmethod
    def normalize_fact_values(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        return {
            str(key): (
                item
                if isinstance(item, str)
                else json.dumps(item, ensure_ascii=False, separators=(",", ":"))
            )
            for key, item in value.items()
        }
