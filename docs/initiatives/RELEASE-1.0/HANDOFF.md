# HANDOFF · 明镜 → 北辰／用户（IMP-22c）

| 字段 | 值 |
| --- | --- |
| 阶段 | **评测执行 · N 栏人工波** |
| 从 | 明镜（IMP-22c 抽检完成） |
| 到 | **北辰／用户**（安排评员 A／B · IMP-22d） |
| 日期 | 2026-09-23 |
| **裁定** | **包就绪待双人评** |
| 硬句 | **≠** 场景 N≥80% · **≠** FZ-05 总通过 · live≠N 通过 |

## 完成内容

- 抽检执行包诚实性：无代填通过；28／28 指针可追溯；与 `fz05_rubric_v0`／`n_review_sheet_v0` 一致；硬约束／T05 未混入
- 报告：[`reviews/明镜-RELEASE-1.0-切片IMP22-N人工抽检.md`](./reviews/明镜-RELEASE-1.0-切片IMP22-N人工抽检.md)

## 权威路径

- 执行包：`specs/灵枢-RELEASE-1.0-切片IMP22-fz05-N栏执行包.md`
- 样本：`specs/fz05-imp22-n-samples/`（`batch_id=imp22_8e46df`）
- 量表／模板：IMP-19 短注 · IMP-20 `n_review_sheet_v0`

## 已决／未决

- 已决：IMP-22c **包就绪**；评分列全 **待人工**；禁止代填
- 未决：双人评与金标锁定（IMP-22d）；N／总通过仍开
- 开项 Q-ID：无

## 验证

- 静态全量：28 JSON＋MANIFEST＋执行包表交叉对齐；`n_column=pending_human`；`fz05_total_pass=false`
- 脚本旁证：`live_runner`／拉样脚本强制 pending，不写 N 通过
- 未执行：真人双评；有钥重跑；全仓 backend-quality

## 遗留风险

- 样本＝`teaching_reply` live transcript≠全图／生产工具／journal 总线
- 金标格尚未真人标定

## 下一角色／唯一动作

**北辰／用户**：指定评员 A／B（互不可见），按执行包先评金标 8 再评正式 20（IMP-22d）。
