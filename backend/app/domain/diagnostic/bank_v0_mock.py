"""Frozen diagnostic bank ``diagnostic_bank_v0_mock`` (灵枢 T2.2).

Read-only constants. Sessions pin ``bank_ref`` at creation; do not hot-swap.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

BANK_REF = "diagnostic_bank_v0_mock"
BANK_VERSION = "0.1.0"
REQUIRED_QUESTION_COUNT = 4
BANK_LOCALE = "zh-CN"

SkillTheme = Literal["C1", "C2", "C3", "PREF"]
ItemType = Literal["mcq", "short_text"]

DISCLAIMER = (
    "以上为入学诊断建议，需在课堂中验证；不会自动跳过任何节点。"
)

# Soft-skip phrases for Q4 (case-insensitive for Latin; exact CN substrings).
SOFT_SKIP_PHRASES: frozenset[str] = frozenset(
    {
        "不知道",
        "不确定",
        "idk",
        "i don't know",
        "i dont know",
        "not sure",
    }
)

# Whitelist keywords → correct (score 1.0) for short_text Q4.
SHORT_TEXT_KEYWORDS: frozenset[str] = frozenset(
    {
        "schema",
        "json",
        "截断",
        "max_tokens",
        "max tokens",
        "校验",
        "结构化",
        "temperature",
        "提示",
        "prompt",
    }
)

# Optional misconception when user implies retry-only guarantees schema.
RETRY_ONLY_SCHEMA_PATTERNS: frozenset[str] = frozenset(
    {
        "多问一次",
        "再问一次",
        "重试就能",
        "再试一次就",
        "retry until",
        "just retry",
        "keep asking",
    }
)


@dataclass(frozen=True, slots=True)
class McqOption:
    id: str
    label: str


@dataclass(frozen=True, slots=True)
class BankQuestion:
    question_id: str
    order: int
    skill_theme: SkillTheme
    item_type: ItemType
    stem: str
    options: tuple[McqOption, ...] | None
    rubric_ref: str
    estimated_seconds: int
    required: bool
    correct_option_id: str | None
    misconception_by_option: dict[str, str]
    feedback_correct: str
    feedback_incorrect: str
    feedback_partial: str
    feedback_skipped: str


MISCONCEPTION_LABELS: dict[str, tuple[str, SkillTheme]] = {
    "mis_temp_as_billing": ("把 temperature 误当成计费单位", "C1"),
    "mis_temp_as_json": ("把 temperature 误当成强制 JSON 输出", "C1"),
    "mis_temp_as_sharding": ("把 temperature 误当成向量库分片配置", "C1"),
    "mis_rag_temp_only": ("RAG 失败时只调 temperature", "C2"),
    "mis_rag_drop_system": ("RAG 失败时先删系统提示", "C2"),
    "mis_rag_as_sql": ("把用户问题当作 SQL 在业务库执行", "C2"),
    "mis_ckpt_as_auth": ("把 checkpoint 当成鉴权替代", "C3"),
    "mis_ckpt_as_web": ("把 checkpoint 当成任意写请求能力", "C3"),
    "mis_ckpt_as_mastery": ("把 checkpoint 当成掌握真理写入", "C3"),
    "mis_retry_only_schema": ("以为只靠多问一次就能保证 schema", "C1"),
}


QUESTIONS: tuple[BankQuestion, ...] = (
    BankQuestion(
        question_id="dq_v0_01",
        order=1,
        skill_theme="C1",
        item_type="mcq",
        stem=(
            "调用聊天模型 API 时，下列哪一项最准确地描述「temperature」的常见作用？"
        ),
        options=(
            McqOption(
                id="A",
                label="控制输出随机性 / 多样性（较高通常更发散）",
            ),
            McqOption(
                id="B",
                label="控制单次请求的计费货币单位",
            ),
            McqOption(
                id="C",
                label="强制模型只能输出 JSON",
            ),
            McqOption(
                id="D",
                label="决定向量库的分片数量",
            ),
        ),
        rubric_ref="rubric_dq_v0_01_mcq",
        estimated_seconds=45,
        required=True,
        correct_option_id="A",
        misconception_by_option={
            "B": "mis_temp_as_billing",
            "C": "mis_temp_as_json",
            "D": "mis_temp_as_sharding",
        },
        feedback_correct="temperature 通常用于调节输出随机性与多样性。",
        feedback_incorrect=(
            "temperature 更常用于调节生成随机性，而不是计费、强制 JSON 或向量分片。"
        ),
        feedback_partial="",
        feedback_skipped="",
    ),
    BankQuestion(
        question_id="dq_v0_02",
        order=2,
        skill_theme="C2",
        item_type="mcq",
        stem=(
            "在典型 RAG 流水线中，「检索 → 生成」失败时，下列哪项是更优先排查的方向？"
        ),
        options=(
            McqOption(
                id="A",
                label="检索是否召回了与问题相关的片段（命中质量 / top-k / 切片）",
            ),
            McqOption(
                id="B",
                label="仅调高 temperature 直到答案「看起来通顺」",
            ),
            McqOption(
                id="C",
                label="删除全部系统提示后重试",
            ),
            McqOption(
                id="D",
                label="把用户问题直接当作 SQL 在业务库执行",
            ),
        ),
        rubric_ref="rubric_dq_v0_02_mcq",
        estimated_seconds=50,
        required=True,
        correct_option_id="A",
        misconception_by_option={
            "B": "mis_rag_temp_only",
            "C": "mis_rag_drop_system",
            "D": "mis_rag_as_sql",
        },
        feedback_correct="优先核对检索命中质量，再谈生成侧调参。",
        feedback_incorrect=(
            "RAG 失败时更优先检查检索召回与切片质量，而不是只调 temperature 或改跑 SQL。"
        ),
        feedback_partial="",
        feedback_skipped="",
    ),
    BankQuestion(
        question_id="dq_v0_03",
        order=3,
        skill_theme="C3",
        item_type="mcq",
        stem=(
            "使用 LangGraph（或同类状态图 Agent）时，checkpoint / 持久化状态主要用于？"
        ),
        options=(
            McqOption(
                id="A",
                label="在失败或人机中断后恢复图运行，避免从头重跑",
            ),
            McqOption(
                id="B",
                label="替代所有鉴权与对象级授权",
            ),
            McqOption(
                id="C",
                label="自动向任意网站发写请求",
            ),
            McqOption(
                id="D",
                label="把掌握概率写成不可变真理",
            ),
        ),
        rubric_ref="rubric_dq_v0_03_mcq",
        estimated_seconds=50,
        required=True,
        correct_option_id="A",
        misconception_by_option={
            "B": "mis_ckpt_as_auth",
            "C": "mis_ckpt_as_web",
            "D": "mis_ckpt_as_mastery",
        },
        feedback_correct="checkpoint 主要用于中断/失败后恢复图状态。",
        feedback_incorrect=(
            "checkpoint 侧重状态恢复，不能替代鉴权、任意外发写请求或掌握判定。"
        ),
        feedback_partial="",
        feedback_skipped="",
    ),
    BankQuestion(
        question_id="dq_v0_04",
        order=4,
        skill_theme="C1",
        item_type="short_text",
        stem=(
            "用一两句话说明：当你的模型输出不符合预期 schema 时，"
            "你会先检查哪两件事？（也可写「不确定」）"
        ),
        options=None,
        rubric_ref="rubric_dq_v0_04_short",
        estimated_seconds=90,
        required=True,
        correct_option_id=None,
        misconception_by_option={},
        feedback_correct="你提到了与 schema/提示/截断等相关的检查方向，信号偏扎实。",
        feedback_incorrect="",
        feedback_partial=(
            "回答已记录；建议在课堂中结合 schema 校验、截断与提示约束再验证。"
        ),
        feedback_skipped="已记录为软跳过；课堂中可再补充你的排查习惯。",
    ),
)

QUESTIONS_BY_ID: dict[str, BankQuestion] = {q.question_id: q for q in QUESTIONS}


def assert_bank_invariants() -> None:
    """Raise AssertionError if the frozen bank is inconsistent."""
    assert 3 <= len(QUESTIONS) <= 5
    assert len(QUESTIONS) == REQUIRED_QUESTION_COUNT
    assert list(q.order for q in QUESTIONS) == list(range(1, len(QUESTIONS) + 1))
    for q in QUESTIONS:
        assert q.skill_theme in {"C1", "C2", "C3", "PREF"}
        assert q.required is True
        if q.item_type == "mcq":
            assert q.options is not None and len(q.options) >= 2
            assert q.correct_option_id is not None
            option_ids = [o.id for o in q.options]
            assert option_ids.count(q.correct_option_id) == 1
        else:
            assert q.options is None
            assert q.correct_option_id is None
    total_seconds = sum(q.estimated_seconds for q in QUESTIONS)
    assert total_seconds <= 300
    assert all(q.estimated_seconds <= 90 for q in QUESTIONS)


assert_bank_invariants()
