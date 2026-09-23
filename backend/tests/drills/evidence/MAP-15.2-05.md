# 证据包条目 · MAP-15.2-05／DRILL-F9

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `TC-DRILL-HELP-01`／`DRILL-F9`／`MAP-15.2-05` |
| 2. 环境 | local／pytest；入口：accept（`request_help`）＋`ClassroomTeachGraph.run_turn`／`reply_node` |
| 3. 前置勾选 | ☑ 样本 thread ☑ 幂等键 ☑ Help 受理先落库 □ 独立 Help Command 表（未齐） |
| 4. 步骤实际 vs 大纲 | 大纲：Help 已提交后回复失败→不双写；实际：注入在 `reply_node`（图内最小可证） |
| 5. 期望 vs 实际 | 期望：受理保留＋同键 replay＋关钩补回复；实际：与测一致 |
| 6. 证据附件指针 | `test_help_reply_keeps_help_accept_no_double_write`；IMP15-D04 抽检 |
| 7. 结果 | **有条件绿（进程内）**（≠ Command 表／YZ） |
| 8. 否决项是否触发 | 否；未误伤 Help 提交本身 |

**签字提醒：** Help＝图内最小可证；独立 Command 落库后须复核。
