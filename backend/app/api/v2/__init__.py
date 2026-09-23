"""API v2 routers（Classroom 契约冻结 §4 · ``/api/v2/classroom``）。"""

from fastapi import APIRouter

from app.api.v2 import classroom, dependency_jobs

api_v2_router = APIRouter()
api_v2_router.include_router(classroom.router)
api_v2_router.include_router(dependency_jobs.router)
