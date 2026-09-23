# 证据包条目 · MAP-15.2-10／DRILL-F11

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `DRILL-F11`／`MAP-15.2-10` |
| 2. 环境 | local／pytest Memory facade；入口：`TeachGraph.invoke`／`process_claimed_run`＋`drain_classroom_v2_runs`；镜像：N/A |
| 3. 前置勾选 | ☑ 样本 thread ☑ 幂等键 □ API 无模型钥（单测） ☑ 观测可刮（`drill_fault_scene`／`drill_id`） |
| 4. 步骤实际 vs 大纲 | 大纲：load／恢复后、图 invoke 前拒不兼容；安全失败；实际：`LA_DRILL_FAULT=ckpt_incompat` → `DRILL_CKPT_INCOMPAT`；drain 落 `failed`＋唯一终态事件 |
| 5. 期望 vs 实际 | 期望：禁静默续跑；无 `run.completed`；码 ≠ `DRILL_CKPT_WRITE`；实际：与测一致 |
| 6. 证据附件指针 | `test_imp17_drill_fault.py::test_ckpt_incompat_safe_fail_no_silent_resume`；明镜抽检 `reviews/明镜-RELEASE-1.0-切片IMP17-D04再余抽检.md` |
| 7. 结果 | **有条件绿（进程内）**（≠ 真 PG schema／图版本迁移矩阵／YZ） |
| 8. 否决项是否触发 | 否；未与 F1-c `ckpt_write` 混勾；无假恢复成功助手 Commit |

**签字提醒：** 骨架／进程内 PASS ≠ YZ／COND-MJ 交付全绿。
