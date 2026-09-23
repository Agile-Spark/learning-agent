# 证据包条目 · MAP-15.2-08／DRILL-F10

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `TC-DRILL-JRN-01`／`DRILL-F10`／`MAP-15.2-08` |
| 2. 环境 | local／pytest Memory facade；入口：`process_claimed_run`／`append_journal_event`／`mark_run_started`；镜像：N/A |
| 3. 前置勾选 | ☑ 样本 thread ☑ 幂等键 □ API 无模型钥（单测） □ 观测可刮（details 断言） |
| 4. 步骤实际 vs 大纲 | 大纲：journal 写失败→中止裸片段；实际：`LA_DRILL_FAULT=journal_write`，写路径抛 `DRILL_JOURNAL_WRITE`；drain 不 `_best_effort_fail` |
| 5. 期望 vs 实际 | 期望：无 `run.started`／终态权威片段；Run 非假终态；实际：与测一致 |
| 6. 证据附件指针 | `test_imp16_drill_fault.py::test_journal_write_aborts_no_naked_fragment`；明镜抽检 `reviews/明镜-RELEASE-1.0-切片IMP16-D04余抽检.md` |
| 7. 结果 | **有条件绿（进程内）**（≠ Compose／YZ；SSE 裸片段仅进程内可证） |
| 8. 否决项是否触发 | 否；未用整 worker 杀掉／`ckpt_write` 冒充本行 |

**签字提醒：** 骨架／进程内 PASS ≠ YZ／COND-MJ 交付全绿。
