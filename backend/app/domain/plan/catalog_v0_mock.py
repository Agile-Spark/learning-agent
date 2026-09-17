"""Frozen course catalog ``course_catalog_v0_mock`` (灵枢 T2.3).

Read-only constants. Plan sessions pin ``catalog_ref`` + ``course_version_id``;
do not hot-swap mid-session. Aligns themes C1/C2/C3 with diagnostic_bank_v0_mock.
"""

from __future__ import annotations

from dataclasses import dataclass

CATALOG_REF = "course_catalog_v0_mock"
CATALOG_VERSION = "0.1.0"
CATALOG_LOCALE = "zh-CN"

# Default when tech_topic mapping misses (待确认 Q1).
DEFAULT_COURSE_VERSION_ID = "cv_mock_c1_llm_v0"


@dataclass(frozen=True, slots=True)
class CatalogNode:
    node_id: str
    order: int
    title: str
    prereqs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CourseVersion:
    course_version_id: str
    slug: str
    title: str
    theme: str  # C1 | C2 | C3
    semver: str
    status: str  # published
    nodes: tuple[CatalogNode, ...]


C1_NODES: tuple[CatalogNode, ...] = (
    CatalogNode("sk_c1_01_api_call", 1, "调用聊天模型 API", ()),
    CatalogNode(
        "sk_c1_02_prompt_structure",
        2,
        "提示结构与角色分工",
        ("sk_c1_01_api_call",),
    ),
    CatalogNode(
        "sk_c1_03_structured_output",
        3,
        "结构化输出与 schema 校验",
        ("sk_c1_02_prompt_structure",),
    ),
    CatalogNode(
        "sk_c1_04_failure_modes",
        4,
        "温度、截断与失败解释",
        ("sk_c1_01_api_call",),
    ),
    CatalogNode(
        "sk_c1_05_mini_eval",
        5,
        "最小评测脚本（技术问答助手）",
        ("sk_c1_03_structured_output", "sk_c1_04_failure_modes"),
    ),
)

C2_NODES: tuple[CatalogNode, ...] = (
    CatalogNode("sk_c2_01_chunk", 1, "文档切片", ()),
    CatalogNode("sk_c2_02_retrieve", 2, "检索与 top-k", ("sk_c2_01_chunk",)),
    CatalogNode(
        "sk_c2_03_generate_cite",
        3,
        "生成与引用展示",
        ("sk_c2_02_retrieve",),
    ),
    CatalogNode(
        "sk_c2_04_miss_analysis",
        4,
        "未命中 / 错命中分析",
        ("sk_c2_02_retrieve",),
    ),
    CatalogNode(
        "sk_c2_05_corpus_swap",
        5,
        "换语料或 top-k 的抽检",
        ("sk_c2_03_generate_cite", "sk_c2_04_miss_analysis"),
    ),
)

C3_NODES: tuple[CatalogNode, ...] = (
    CatalogNode("sk_c3_01_state_graph", 1, "状态图与节点职责", ()),
    CatalogNode(
        "sk_c3_02_tool_loop",
        2,
        "工具调用闭环",
        ("sk_c3_01_state_graph",),
    ),
    CatalogNode(
        "sk_c3_03_checkpoint",
        3,
        "Checkpoint / 失败恢复",
        ("sk_c3_01_state_graph",),
    ),
    CatalogNode(
        "sk_c3_04_hitl",
        4,
        "人机确认点",
        ("sk_c3_02_tool_loop",),
    ),
    CatalogNode(
        "sk_c3_05_mini_agent",
        5,
        "迷你 Agent 与基础评测",
        ("sk_c3_03_checkpoint", "sk_c3_04_hitl"),
    ),
)

COURSE_C1 = CourseVersion(
    course_version_id="cv_mock_c1_llm_v0",
    slug="mock-c1-llm-intro",
    title="C1 LLM 应用开发入门",
    theme="C1",
    semver="0.1.0",
    status="published",
    nodes=C1_NODES,
)

COURSE_C2 = CourseVersion(
    course_version_id="cv_mock_c2_rag_v0",
    slug="mock-c2-rag-qa",
    title="C2 RAG 知识库问答",
    theme="C2",
    semver="0.1.0",
    status="published",
    nodes=C2_NODES,
)

COURSE_C3 = CourseVersion(
    course_version_id="cv_mock_c3_agent_v0",
    slug="mock-c3-agent-langgraph",
    title="C3 Agent 与 LangGraph",
    theme="C3",
    semver="0.1.0",
    status="published",
    nodes=C3_NODES,
)

COURSES: tuple[CourseVersion, ...] = (COURSE_C1, COURSE_C2, COURSE_C3)

COURSES_BY_ID: dict[str, CourseVersion] = {
    c.course_version_id: c for c in COURSES
}

# Substring hits (case-insensitive). Priority when multi-hit: C3 > C2 > C1.
_C3_KEYWORDS: frozenset[str] = frozenset(
    {"langgraph", "langchain", "agent", "mcp", "checkpoint"}
)
_C2_KEYWORDS: frozenset[str] = frozenset(
    {"rag", "检索", "切片", "citation"}
)
_C1_KEYWORDS: frozenset[str] = frozenset(
    {"llm", "prompt", "温度", "temperature", "结构化输出", "fastapi"}
)


def map_tech_topic_to_course_version_id(tech_topic: str | None) -> str:
    """Deterministic tech_topic → course_version_id (C3 > C2 > C1 > default C1)."""
    text = (tech_topic or "").strip().lower()
    if not text:
        return DEFAULT_COURSE_VERSION_ID

    def _hits(keywords: frozenset[str]) -> bool:
        return any(k.lower() in text for k in keywords)

    if _hits(_C3_KEYWORDS):
        return COURSE_C3.course_version_id
    if _hits(_C2_KEYWORDS):
        return COURSE_C2.course_version_id
    if _hits(_C1_KEYWORDS):
        return COURSE_C1.course_version_id
    return DEFAULT_COURSE_VERSION_ID


def get_published_course(course_version_id: str) -> CourseVersion | None:
    course = COURSES_BY_ID.get(course_version_id)
    if course is None or course.status != "published":
        return None
    return course


def topological_path_nodes(course: CourseVersion) -> list[CatalogNode]:
    """Stable topo order: dependency depth ascending, then catalog ``order``."""
    by_id = {n.node_id: n for n in course.nodes}
    depth_cache: dict[str, int] = {}

    def depth(node_id: str, stack: set[str]) -> int:
        if node_id in depth_cache:
            return depth_cache[node_id]
        if node_id in stack:
            raise ValueError(f"cycle detected at {node_id}")
        node = by_id.get(node_id)
        if node is None:
            raise ValueError(f"unknown prereq {node_id}")
        stack.add(node_id)
        d = 0
        for pre in node.prereqs:
            d = max(d, depth(pre, stack) + 1)
        stack.remove(node_id)
        depth_cache[node_id] = d
        return d

    for n in course.nodes:
        depth(n.node_id, set())

    ordered = sorted(
        course.nodes,
        key=lambda n: (depth_cache[n.node_id], n.order, n.node_id),
    )
    return list(ordered)


def assert_catalog_invariants() -> None:
    """Raise AssertionError if the frozen catalog is inconsistent."""
    assert CATALOG_REF == "course_catalog_v0_mock"
    assert len(COURSES) == 3
    for course in COURSES:
        assert course.status == "published"
        assert len(course.nodes) >= 1
        ids = [n.node_id for n in course.nodes]
        assert len(ids) == len(set(ids))
        by_id = {n.node_id: n for n in course.nodes}
        for n in course.nodes:
            for pre in n.prereqs:
                assert pre in by_id, f"missing prereq {pre} in {course.course_version_id}"
        path = topological_path_nodes(course)
        assert len(path) == len(course.nodes)
        assert map_tech_topic_to_course_version_id(None) == DEFAULT_COURSE_VERSION_ID


assert_catalog_invariants()
