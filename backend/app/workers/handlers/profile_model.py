"""Execute profile-model jobs in the model-bearing agent worker."""

from __future__ import annotations

import logging

from app.application.profile_model_jobs import (
    claim_profile_model_job,
    complete_profile_model_job,
)
from app.application.profile_service import ProfileService, profile_to_response_dict
from app.core.errors import AppError

logger = logging.getLogger(__name__)


def drain_profile_model_jobs(*, worker_id: str, max_jobs: int = 1) -> int:
    processed = 0
    for _ in range(max_jobs):
        job = claim_profile_model_job(worker_id)
        if job is None:
            break
        try:
            service = ProfileService()
            if job.operation == "chat":
                if not job.message:
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message="message must not be empty",
                        status_code=400,
                    )
                chat_result = service.append_chat_turn(job.user_id, job.message)
                pending = chat_result.pending_draft
                complete_profile_model_job(
                    job.job_id,
                    result={
                        "kind": "chat",
                        "user_message": chat_result.user_message,
                        "assistant_message": chat_result.assistant_message,
                        "profile": profile_to_response_dict(chat_result.profile),
                        "model": {
                            "gateway_role": chat_result.gateway_role,
                            "model_policy_ref": chat_result.model_policy_ref,
                            "prompt_ref": chat_result.prompt_ref,
                        },
                        "usage": {"budget_role": chat_result.budget_role},
                        "suggested_profile_updates": chat_result.suggested_profile_updates,
                        "pending_draft": pending,
                    },
                )
            else:
                if not job.locale:
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message="locale must be zh or en",
                        status_code=400,
                    )
                regenerate_result = service.regenerate(job.user_id, locale=job.locale)
                complete_profile_model_job(
                    job.job_id,
                    result={
                        "kind": "regenerate",
                        "profile": profile_to_response_dict(regenerate_result.profile),
                        "job_id": regenerate_result.job_id,
                        "status": regenerate_result.status,
                    },
                )
        except AppError as exc:
            complete_profile_model_job(
                job.job_id,
                error={
                    "code": exc.code,
                    "message": exc.message,
                    "status_code": exc.status_code,
                    "details": dict(exc.details or {}),
                },
            )
            logger.warning(
                "profile_model_job_failed job_id=%s operation=%s code=%s",
                job.job_id,
                job.operation,
                exc.code,
            )
        except Exception as exc:  # noqa: BLE001
            complete_profile_model_job(
                job.job_id,
                error={
                    "code": "INTERNAL_ERROR",
                    "message": "Profile model job failed",
                    "status_code": 500,
                },
            )
            logger.exception(
                "profile_model_job_crashed job_id=%s operation=%s error=%s",
                job.job_id,
                job.operation,
                type(exc).__name__,
            )
        processed += 1
    return processed
