# 证据包条目 · MAP-15.2-03／DRILL-F3

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `DRILL-F3`／`MAP-15.2-03` |
| 2. 环境 | local／pytest Memory facade；入口：`iter_classroom_v2_sse`＋snapshot／journal 游标；镜像：N/A |
| 3. 前置勾选 | ☑ 样本 thread ☑ 幂等键 □ API 无模型钥（单测） □ 观测可刮（details／note 断言） |
| 4. 步骤实际 vs 大纲 | 大纲：活跃 Run 上强制 SSE 断流；Run 继续；重进靠 snapshot＋after_seq；实际：`LA_DRILL_FAULT=sse_disconnect`，generator `return`（**未** cancel），断后 status=`running`，关钩后 finalize `succeeded` |
| 5. 期望 vs 实际 | 期望：断流≠cancel／fail；游标续订无权威双写；实际：与测一致；`run.accepted` 计数=1 |
| 6. 证据附件指针 | `test_imp17_drill_fault.py::test_sse_disconnect_does_not_cancel_run_recoverable_via_cursor`；明镜抽检 `reviews/明镜-RELEASE-1.0-切片IMP17-D04再余抽检.md` |
| 7. 结果 | **有条件绿（进程内）**（≠ 真浏览器关页／Compose；≠ YZ） |
| 8. 否决项是否触发 | 否；断流未杀 Run；未用 `worker_crash`／整杀冒充 |

**签字提醒：** 骨架／进程内 PASS ≠ YZ／COND-MJ 交付全绿。
