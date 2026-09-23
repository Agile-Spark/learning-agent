# 证据包条目 · MAP-15.2-07／DRILL-F1-c

| 字段 | 填写 |
| --- | --- |
| 1. 场景 ID／COND ID | `DRILL-F1-c`／`MAP-15.2-07` |
| 2. 环境 | local／pytest Memory facade；入口：`process_claimed_run`／`drain_classroom_v2_runs` |
| 3. 前置勾选 | ☑ 样本 Run ☑ finalize 后注入 □ 真 AsyncPostgresSaver put 故障 |
| 4. 步骤实际 vs 大纲 | 大纲：权威已提交后 ckpt 写失败→禁二次 Commit；实际：`finalize_run` 后 `raise_if_ckpt_write_fault` |
| 5. 期望 vs 实际 | 期望：终态 journal＝1＋二次 finalize CONFLICT＋drain 不膨胀；实际：与测一致 |
| 6. 证据附件指针 | `test_ckpt_write_keeps_authority_no_second_commit`／`test_drain_ckpt_write_does_not_second_finalize` |
| 7. 结果 | **有条件绿（进程内）**（≠ 真 ckpt／YZ） |
| 8. 否决项是否触发 | 否；未二次 Commit／未权威回滚 |

**签字提醒：** ckpt＝finalize 后注入点；≠ 图中途 put 真故障取证。
