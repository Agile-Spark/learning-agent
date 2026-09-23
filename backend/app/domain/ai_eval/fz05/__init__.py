"""FZ-05 UAT-T01～T04 正向评测资产（IMP-19 · 第一波）。

≠ FZ-05 总通过；N 栏人工评阅另波；硬约束／T05 不得填本轨。
"""

from app.domain.ai_eval.fz05.fixtures import (
    FZ05_EVAL_SET_ID,
    FZ05_EVAL_SET_VERSION,
    all_fixture_ids,
    get_fixture,
    list_fixtures_for_scenario,
)
from app.domain.ai_eval.fz05.live_runner import (
    live_key_ready,
    n_sample_specs,
    run_live_n_sample,
    run_live_smoke_or_skip_reason,
    write_live_n_sample_batch,
)

__all__ = [
    "FZ05_EVAL_SET_ID",
    "FZ05_EVAL_SET_VERSION",
    "all_fixture_ids",
    "get_fixture",
    "list_fixtures_for_scenario",
    "live_key_ready",
    "n_sample_specs",
    "run_live_n_sample",
    "run_live_smoke_or_skip_reason",
    "write_live_n_sample_batch",
]
