# 证据包条目 · MAP-15.2-06／DRILL-F1-b ∪ DRILL-SEC-3

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `DRILL-F1-b`／`DRILL-SEC-3`／`MAP-15.2-06`／`AC-H2-01～03` |
| 2. 环境 | local／pytest；入口：classroom facade `dispatch_tool`／`await_tool_result`／`ingest_tool_result`（进程内 Memory） |
| 3. 前置勾选 | ☑ 样本 thread ☑ 幂等键 ☑ 派发绑定 token／action □ Compose／真 sandbox（未齐） |
| 4. 步骤实际 vs 大纲 | 大纲：`tool_unknown`→对账中禁重派；`late_tool_result`→仅 SB-08a 收据；负向伪造／恢复图拒。实际：与 `test_imp21_drill_fault.py` 一致 |
| 5. 期望 vs 实际 | 期望：F1-b reconciling＋`TOOL_REDISPATCH_FORBIDDEN`；SEC-3 收据＋`fencing_late_write_passed=False`＋执行面拒。实际：6p 独立复跑一致 |
| 6. 证据附件指针 | `test_tool_unknown_enter_reconciling_no_blind_redispatch`；`test_late_tool_result_archive_only_ac_h2`；抽检 `明镜-RELEASE-1.0-切片IMP21-MAP06抽检.md` |
| 7. 结果 | **有条件绿（进程内）**（≠ YZ／Compose／D-04 全关） |
| 8. 否决项是否触发 | 否；未与 `ckpt_write`／`worker_crash`／F2 Redis 混勾；合法归档未冒充 fencing 晚写通过 |

**签字提醒：** 进程内 Memory 账本绿 ≠ Compose／真 sandbox／YZ／对外灰度。
