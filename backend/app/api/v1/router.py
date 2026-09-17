"""Aggregate API v1 routers."""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    classroom,
    courses,
    data_rights,
    goals,
    health,
    me,
    practices,
    project,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(goals.router)
api_router.include_router(courses.router)
api_router.include_router(classroom.router)
api_router.include_router(practices.router)
api_router.include_router(project.router)
api_router.include_router(data_rights.router)
