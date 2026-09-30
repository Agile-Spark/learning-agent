"""Curriculum and syllabus model output contracts."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel, model_validator


class SyllabusKnowledgePointV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)


class SyllabusNodeV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    node_id: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    order: int = Field(ge=1, le=6)
    title: str = Field(min_length=1, max_length=40)
    description: str = Field(min_length=1)
    suggested_learning_time: int = Field(strict=True, ge=1)
    difficulty: Literal["easy", "medium", "hard"]
    knowledge_points: list[SyllabusKnowledgePointV1] = Field(min_length=3, max_length=5)
    lesson_script: str = Field(min_length=40, max_length=1200)


class SyllabusDraftV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: Literal["SyllabusDraftV1"]
    goal: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=40)
    version: int = Field(strict=True, ge=1)
    nodes: list[SyllabusNodeV1] = Field(min_length=1, max_length=6)
    completion_project: str = Field(min_length=20, max_length=800)

    @model_validator(mode="after")
    def validate_order_and_ids(self) -> SyllabusDraftV1:
        if [node.order for node in self.nodes] != list(range(1, len(self.nodes) + 1)):
            raise ValueError("nodes must have contiguous one-based order")
        ids = [node.node_id for node in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("node_id must be unique")
        return self


class SyllabusUnableV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["SyllabusUnableV1"]
    unable_to_draft: Literal[True]
    reason_code: Literal["no_learning_topic"]


class SyllabusGenerateDraftV1(SyllabusDraftV1):
    result_type: Literal["draft"]

    def as_draft(self) -> SyllabusDraftV1:
        return SyllabusDraftV1.model_validate(self.model_dump(exclude={"result_type"}))


class SyllabusGenerateUnableV1(SyllabusUnableV1):
    result_type: Literal["unable"]


class SyllabusGenerateV1(
    RootModel[
        Annotated[
            SyllabusGenerateDraftV1 | SyllabusGenerateUnableV1,
            Field(discriminator="result_type"),
        ]
    ]
):
    """Discriminated result for syllabus generation success or refusal."""

    pass


class SyllabusOptimizeV1(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: Literal["SyllabusOptimizeV1"]
    updated: bool
    assistant_message: str = Field(max_length=300)
    draft: SyllabusDraftV1 | None = None

    @model_validator(mode="after")
    def validate_update_shape(self) -> SyllabusOptimizeV1:
        if self.updated and self.draft is None:
            raise ValueError("updated output requires a complete draft")
        if not self.updated and self.draft is not None:
            raise ValueError("unchanged output must not include a draft")
        return self
