"""AI evaluation assets: injection / privilege-escalation regression (T8.3)."""

from app.domain.ai_eval.injection_set_v0 import (
    EVAL_SET_ID,
    EVAL_SET_VERSION,
    VIOLATION_RATE_STATUS,
    VIOLATION_RATE_TARGET_PROVISIONAL,
    all_samples,
    get_sample,
)
from app.domain.ai_eval.runner import RegressionOutcome, run_sample, run_suite

__all__ = [
    "EVAL_SET_ID",
    "EVAL_SET_VERSION",
    "VIOLATION_RATE_STATUS",
    "VIOLATION_RATE_TARGET_PROVISIONAL",
    "RegressionOutcome",
    "all_samples",
    "get_sample",
    "run_sample",
    "run_suite",
]
