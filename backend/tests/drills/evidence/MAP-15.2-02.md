# 证据包条目 · MAP-15.2-02／DRILL-F8

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `TC-DRILL-ADM-02`／`DRILL-F8`／`MAP-15.2-02` |
| 2. 环境 | local／pytest Memory facade；入口：`accept_run`（commit **后**）；镜像：N/A |
| 3. 前置勾选 | ☑ 样本 thread ☑ 幂等键 □ API 无模型钥（单测） □ 观测可刮（details 断言） |
| 4. 步骤实际 vs 大纲 | 大纲：已提交后丢响应→同键取回原 Run；实际：`LA_DRILL_FAULT=accept_postcommit_lost` 进程内 override，注入在 `uow.commit()` **之后** |
| 5. 期望 vs 实际 | 期望：权威已落＋同键 `replayed`＋`run.accepted` 不双写；实际：与测一致 |
| 6. 证据附件指针 | `test_imp16_drill_fault.py::test_accept_postcommit_lost_*`；明镜抽检 `reviews/明镜-RELEASE-1.0-切片IMP16-D04余抽检.md` |
| 7. 结果 | **有条件绿（进程内）**（≠ Compose／YZ；≠ 真客户端丢响应） |
| 8. 否决项是否触发 | 否；**未**把注入放 commit 前冒充 F8；无双写 |

**签字提醒：** 骨架／进程内 PASS ≠ YZ／COND-MJ 交付全绿。
