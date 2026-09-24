"""Diagnostic model output contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DiagnosticFollowupV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: Literal["DiagnosticFollowupV1"]
    question: str = Field(min_length=1, max_length=200)

    @field_validator("question")
    @classmethod
    def one_question_only(cls, value: str) -> str:
        if value.count("?") + value.count("？") > 1:
            raise ValueError("question may contain at most one question mark")
        numbered = sum(1 for line in value.splitlines() if line.strip()[:1].isdigit())
        if numbered > 1:
            raise ValueError("question may contain at most one numbered line")
        return value

