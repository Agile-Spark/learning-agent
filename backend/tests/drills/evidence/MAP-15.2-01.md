# 证据包条目 · MAP-15.2-01／DRILL-F7

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `TC-DRILL-ADM-01`／`DRILL-F7`／`MAP-15.2-01` |
| 2. 环境 | local／pytest Memory facade；入口：`accept_run`（API 受理面等价）；镜像：N/A |
| 3. 前置勾选 | ☑ 样本 thread ☑ 幂等键 □ API 无模型钥（单测） □ 观测可刮（details 断言） |
| 4. 步骤实际 vs 大纲 | 大纲：commit 前失败→回滚→同键重试；实际：`LA_DRILL_FAULT=accept_precommit` 进程内 override |
| 5. 期望 vs 实际 | 期望：无半写 Run／journal＋重受理成功；实际：与测一致 |
| 6. 证据附件指针 | `test_imp15_drill_fault.py`；明镜抽检 `reviews/明镜-RELEASE-1.0-切片IMP15-D04抽检.md` |
| 7. 结果 | **有条件绿（进程内）**（≠ Compose／YZ） |
| 8. 否决项是否触发 | 否；半写假绿未触发 |

**签字提醒：** 骨架／进程内 PASS ≠ YZ／COND-MJ 交付全绿。
