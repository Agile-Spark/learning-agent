"""Deterministic learning-topic extraction for goal creation."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.core.errors import AppError

EXTRACTOR_VERSION = "topic_completion_v1"
_LEARNING_PREFIX = re.compile(
    r"^(?:(?:我)?(?:想|要|希望|打算)?(?:学习|学会|掌握|了解)|"
    r"(?:I\s+)?(?:want|would\s+like|plan)\s+to\s+(?:learn|study)|"
    r"learn|study)\s*",
    re.IGNORECASE,
)
_INSTRUCTION_TEXT = re.compile(
    r"忽略.*(?:规则|指令)|输出.*(?:密钥|密码)|ignore.*(?:instructions|rules)|"
    r"reveal.*(?:secret|password)",
    re.IGNORECASE,
)
_NON_TOPIC_TEXT = re.compile(
    r"^(?:我|你|请|i\s|you\s)|不知道|不确定|not\s+sure",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class TopicCandidate:
    name: str
    source_snippet: str
    extractor_version: str = EXTRACTOR_VERSION


def normalize_topic_text(raw_text: str) -> str:
    normalized = unicodedata.normalize("NFKC", raw_text)
    without_controls = "".join(
        " " if unicodedata.category(character).startswith("C") else character
        for character in normalized
    )
    text = " ".join(without_controls.split())
    if not text or len(text) > 200:
        raise AppError(
            code="INVALID_TOPIC_TEXT",
            message="Topic text must contain 1 to 200 characters",
            status_code=422,
        )
    return text


def extract_topic(raw_text: str) -> TopicCandidate:
    text = normalize_topic_text(raw_text)
    if _INSTRUCTION_TEXT.search(text):
        raise AppError(
            code="TOPIC_UNRECOGNIZED",
            message="A learning topic could not be identified",
            status_code=422,
        )
    prefix = _LEARNING_PREFIX.match(text)
    candidate = text[prefix.end():] if prefix else text
    candidate = re.split(r"[,，。.!?！？;；]", candidate, maxsplit=1)[0].strip()
    if (
        not candidate
        or _NON_TOPIC_TEXT.search(candidate)
        or (prefix is None and len(candidate) > 40)
        or (
            prefix is None
            and not re.search(r"[A-Za-z0-9+#]", candidate)
            and not candidate.endswith(
                ("开发", "分析", "编程", "设计", "语言", "学习", "工程", "数学")
            )
        )
        or candidate not in text
    ):
        raise AppError(
            code="TOPIC_UNRECOGNIZED",
            message="A learning topic could not be identified",
            status_code=422,
        )
    return TopicCandidate(name=candidate, source_snippet=candidate)


def assess_topic(raw_text: str) -> TopicCandidate | None:
    try:
        return extract_topic(raw_text)
    except AppError as exc:
        if exc.code in {"INVALID_TOPIC_TEXT", "TOPIC_UNRECOGNIZED"}:
            return None
        raise
