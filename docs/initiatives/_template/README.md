# Initiative 模板

普通新功能与高风险完整流程复制本目录为 `docs/initiatives/MVP-x.y/`（或主题名）。轻量只读、明确修复既有行为、文档配置维护只记简短范围、所有权和验证，不强制本模板、完整 PRD 或 packet；发现新增行为或风险升级时升级。普通流程保留需求双确认，产物按影响写 N/A 与理由；高风险跨模块、安全或迁移落实完整评审。

| 文件 / 子目录 | 用途 |
| --- | --- |
| `STATUS.md` | 当前子阶段、唯一 writer/交接、审批原话/证据、获批 revision/范围、唯一下一动作与生效账本 |
| `IMPACT.md` | **影响面简报（≤80 行且 ≤6000 字符）**：历史经精确路径与章节/行段进入 |
| `packets/<task>.json`（按需） | 指定 writer 维护；正式交接/长文使用，高频代码用路径和必要片段，可无 manifest |
| `OPEN-QUESTIONS.md` | **完整问题账本**；open 总数不限，当前对话聚焦 ≤5，阻塞按依赖任务判断 |
| `HANDOFF.md` | 模板 ≤30 行；填写后 ≤40 行且 ≤2400 字符；可复制多份交接短卡 |
| `product/` | 本轮增量需求、决议草案 |
| `design/` | 交互 / UI 增量 |
| `specs/` | 角色规格、任务拆分、ADR 增量 |
| `reviews/` | 待评审 / 联评意见（未合入前） |
| `notes/` | 临时草稿（可删） |

## 新开检查（上下文预算）

1. 复制本模板 → 填写 `STATUS.md`（`draft`）+ **先写** `IMPACT.md`（触及 baseline / 继承 OPEN-ITEMS / 参与角色）。
2. 每阶段指定唯一 writer（默认主调度，可委派北辰），记录于 STATUS；先交接再换 owner。其他角色交差分，并行独立产物所有权不重叠。问题完整落盘，已决保留 ID、结论与依据，归档保留索引。
3. 角色全文落盘；对下一角色只传 `HANDOFF` 短卡（≤40 行且 ≤2400 字符）。
4. 建议大门禁换会话：`收集` \| `评审` \| `技术设计` \| `实现` \| `发布`；连续性靠 STATUS + IMPACT + HANDOFF，不靠聊天全文。

已批准未生效方案留在 initiative；在明确批准范围内，获批设计/契约增量为实施优先依据，未涉及部分沿用 baseline。**验收通过且实际生效**后才回写 baseline，记录范围与证据。取消或延期保留 initiative 与审批历史，记录原因和恢复条件；正常收口过程件进 `releases/<ver>/`。

## Stage Packet 字段

正式交接/长文按需使用 `packets/<task>.json`；包层包含 `stage`、`task`、`revision`、`instructions`、`files`。文件项包含 `path/start/end`，行号为 1-based 闭区间。`source=approved`（默认）使用整文件字节 `sha256`；`source=working` 使用选中行 UTF-8 内容 `fragment_sha256`，两种指纹互斥；选行算法见 `.codex/rules/context-budget.md`。

`revision` 对应 STATUS 的任务批准修订；指纹实算，不得用 revision 或占位值替代。并行任务分别建清单，指定 writer 唯一写入。

运行 `.codex/scripts/check_context.py --packet <路径>` 验证；加 `--emit` 仅输出验证后片段。普通代码、片段和指纹更新只刷新清单，不重建代理或重新审批；实际批准范围、阶段、任务边界变化或上下文预算耗尽才交接重建，既有有效授权不重问。
