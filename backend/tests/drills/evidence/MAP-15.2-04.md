# 证据包条目 · MAP-15.2-04／DRILL-F1-a

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `DRILL-F1-a`／`MAP-15.2-04` |
| 2. 环境 | local／pytest Memory facade；入口：`drain_classroom_v2_runs`＋`reclaim_after_worker_crash`；镜像：N/A |
| 3. 前置勾选 | ☑ 样本 thread ☑ 幂等键 □ API 无模型钥（单测） □ 观测可刮（details 断言） |
| 4. 步骤实际 vs 大纲 | 大纲：执行中断→reclaim 新 attempt→业务级恢复；实际：`LA_DRILL_FAULT=worker_crash`，drain claim 后抛错→`reclaim`→attempt=2→关钩再跑终态 |
| 5. 期望 vs 实际 | 期望：`status=queued`＋`active_attempt=2`＋再 claim 终态 journal `attempt_no=2`；**禁**只杀即 `failed`；实际：与测一致 |
| 6. 证据附件指针 | `test_imp16_drill_fault.py::test_worker_crash_reclaim_new_attempt_recovers`；明镜抽检 `reviews/明镜-RELEASE-1.0-切片IMP16-D04余抽检.md` |
| 7. 结果 | **有条件绿（进程内）**（≠ Compose 真机租约扫描／YZ；≠ 生产全量 reclaim） |
| 8. 否决项是否触发 | 否；**有**恢复证据（≠ 仅 `STALE_FENCING` 负向骨架） |

**签字提醒：** 骨架／进程内 PASS ≠ YZ／COND-MJ 交付全绿。
