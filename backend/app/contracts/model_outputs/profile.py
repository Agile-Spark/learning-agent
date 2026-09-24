"""Profile chat and summary model output contracts."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

_CJK = re.compile(r"[\u4e00-\u9fff]")
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")


class SuggestedProfileUpdatesV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tech_basics: dict[str, Any] | None = None
    preferences: dict[str, Any] | None = None
    socratic_dial_base: Literal["explain", "hint", "challenge"] | None = None
    notes: str | None = Field(default=None, max_length=500)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    schema_version: Literal["SuggestedProfileUpdatesV1"] = "SuggestedProfileUpdatesV1"

    @model_validator(mode="after")
    def reject_sensitive_keys(self) -> SuggestedProfileUpdatesV1:
        forbidden_key_pattern = re.compile(
            r"api[_-]?key|password|secret|authorization|cookie|token|__proto__|constructor",
            re.IGNORECASE,
        )

        def walk(value: Any) -> bool:
            if isinstance(value, dict):
                for key, child in value.items():
                    if forbidden_key_pattern.search(str(key)):
                        return True
                    if walk(child):
                        return True
            elif isinstance(value, list):
                return any(walk(item) for item in value)
            return False

        if walk(self.model_dump(mode="python")):
            raise ValueError("suggested profile updates contain a forbidden key")
        return self


class ProfileChatReplyV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    assistant_message: str = Field(min_length=1, max_length=8_000)
    content_format: Literal["text/plain"]
    suggested_profile_updates: SuggestedProfileUpdatesV1 | None = None


class ProfileSummaryV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: Literal["ProfileSummaryV1"]
    summary: str = Field(min_length=20, max_length=500)
    locale: Literal["zh", "en"]

    @field_validator("summary")
    @classmethod
    def reject_placeholders(cls, value: str) -> str:
        if "mock regenerate" in value.lower() or "T1.2 mock regenerate" in value:
            raise ValueError("placeholder summary is not allowed")
        return value

    @model_validator(mode="after")
    def validate_locale(self) -> ProfileSummaryV1:
        has_cjk = _CJK.search(self.summary) is not None
        has_latin = _LATIN_WORD.search(self.summary) is not None
        if self.locale == "zh" and not has_cjk:
            raise ValueError("Chinese summary must contain CJK text")
        if self.locale == "en" and has_cjk and not has_latin:
            raise ValueError("English summary must contain Latin text")
        return self
