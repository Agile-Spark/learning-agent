#!/usr/bin/env python3
"""IMP-22b：FZ-05 N 栏 live 拉样（≠ 写入 N 通过）。

用法（在 backend/ 下，需 .env 含 live 非占位钥）::

    set -a && source ../.env && set +a
    uv run python scripts/fz05_imp22_n_sample_batch.py

无钥时打印 skip 原因并以退出码 2 结束。
"""

from __future__ import annotations

import sys
from pathlib import Path

from app.domain.ai_eval.fz05.live_runner import write_live_n_sample_batch


def main() -> int:
    # 默认落盘到 initiative specs 旁，供评阅包引用
    repo = Path(__file__).resolve().parents[2]
    out_dir = (
        repo
        / "docs"
        / "initiatives"
        / "RELEASE-1.0"
        / "specs"
        / "fz05-imp22-n-samples"
    )
    manifest, skip = write_live_n_sample_batch(out_dir)
    if skip:
        print(skip, file=sys.stderr)
        return 2
    print(
        f"wrote {manifest['sample_count']} samples → {out_dir} "
        f"(batch_id={manifest['batch_id']}; n_column=pending_human; "
        f"fz05_total_pass=False)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
