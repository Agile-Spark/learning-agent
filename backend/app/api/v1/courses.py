"""Curriculum read APIs (T3.1) — published course versions only."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.v1.schemas import (
    CourseVersionDetailResponse,
    CourseVersionListItem,
    CourseVersionListResponse,
)
from app.application.curriculum_service import (
    CurriculumService,
    course_version_to_detail,
    course_version_to_list_item,
    get_curriculum_service,
)
from app.core.auth import Principal, require_user
from app.core.errors import OPENAPI_ERROR_RESPONSES, AppError

router = APIRouter(tags=["courses"])

COURSE_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **OPENAPI_ERROR_RESPONSES,
}


@router.get(
    "/courses",
    response_model=CourseVersionListResponse,
    responses=COURSE_ERROR_RESPONSES,
    summary="List published course versions",
    description=(
        "Returns curriculum versions with status=published from CurriculumStore. "
        "Authenticated users may read all published courses (not owner-scoped). "
        "Content may be t32_accepted after T3.2 sign-off; not alone a public-gray gate."
    ),
)
def list_courses(
    principal: Principal = Depends(require_user),
    service: CurriculumService = Depends(get_curriculum_service),
) -> CourseVersionListResponse:
    _ = principal
    items = [
        CourseVersionListItem.model_validate(course_version_to_list_item(v))
        for v in service.list_published()
    ]
    return CourseVersionListResponse(items=items, total=len(items))


@router.get(
    "/courses/{course_version_id}",
    response_model=CourseVersionDetailResponse,
    responses=COURSE_ERROR_RESPONSES,
    summary="Get a published course version",
    description=(
        "Returns nodes, scripts, and rubrics for a published course_version_id. "
        "Draft or missing versions return 404."
    ),
)
def get_course(
    course_version_id: str,
    principal: Principal = Depends(require_user),
    service: CurriculumService = Depends(get_curriculum_service),
) -> CourseVersionDetailResponse:
    _ = principal
    version = service.get_published(course_version_id)
    if version is None:
        raise AppError(
            code="NOT_FOUND",
            message="Course version not found",
            status_code=404,
            details={"course_version_id": course_version_id},
        )
    return CourseVersionDetailResponse.model_validate(course_version_to_detail(version))
