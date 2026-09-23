# 证据包条目 · MAP-15.2-11／DRILL-F12

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `DRILL-F12`／`MAP-15.2-11` |
| 2. 环境 | local／pytest Memory facade；入口：`finalize_run_from_graph`＋`set_stop_race_mid_hook_for_tests`；镜像：N/A |
| 3. 前置勾选 | ☑ 样本 thread ☑ 幂等键 □ API 无模型钥（单测） ☑ 观测可刮（payload `drill_fault_scene`／`drill_id`） |
| 4. 步骤实际 vs 大纲 | 大纲：cancel×完成竞态窗 → 唯一终态；cancel 胜禁助手 succeeded；实际：`LA_DRILL_FAULT=stop_race`，窗内 `request_cancel` → `run.cancelled`；二次 finalize → `CONFLICT_REJECT` |
| 5. 期望 vs 实际 | 期望：journal 终态事件唯一；无双终态；实际：与测一致；助手完成消息未写入 |
| 6. 证据附件指针 | `test_imp17_drill_fault.py::test_stop_race_unique_terminal_cancel_wins`；明镜抽检 `reviews/明镜-RELEASE-1.0-切片IMP17-D04再余抽检.md`；骨架旁证：`test_tc_drill_stop_01_*` |
| 7. 结果 | **有条件绿（进程内）**（≠ Compose 双客户端真机／前端终态联测／YZ） |
| 8. 否决项是否触发 | 否；无 `succeeded`＋`cancelled` 并存；cancel 后未 Commit 新助手权威 |

**签字提醒：** 骨架／进程内 PASS ≠ YZ／COND-MJ 交付全绿。
