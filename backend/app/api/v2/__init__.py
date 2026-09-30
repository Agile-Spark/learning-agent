"""API v2 routers（Classroom 契约冻结 §4 · ``/api/v2/classroom``）。"""

from fastapi import APIRouter

from app.api.v2 import (
    auth,
    classroom,
    classroom_internal,
    courses,
    data_rights,
    dependency_jobs,
    goals,
    health,
    learning,
    me,
    practices,
    project,
)

api_v2_router = APIRouter()
api_v2_router.include_router(health.router)
api_v2_router.include_router(auth.router)
api_v2_router.include_router(me.router)
api_v2_router.include_router(goals.router)
api_v2_router.include_router(learning.router)
api_v2_router.include_router(courses.router)
api_v2_router.include_router(practices.router)
api_v2_router.include_router(project.router)
api_v2_router.include_router(data_rights.router)
api_v2_router.include_router(classroom.router)
api_v2_router.include_router(classroom_internal.router)
api_v2_router.include_router(dependency_jobs.router)
