# 需求与文档管理规范

权威入口：[docs/README.md](../../docs/README.md)。版本命名统一为 **MVP-x.y**（或用户指定版本名）。全体角色（含 subagent）必须遵守；北辰主责范围与收口建议，穹顶主责生效后的架构基线回写。每阶段唯一账本 writer 默认主调度，可委派北辰，STATUS 记录，交接完成后才能更换。

先按 TEAM 选档：轻量只读、明确修复既有行为、文档配置维护只需简短范围、所有权和验证，不强制 initiative/完整 PRD/packet；普通新功能保留需求双确认，文档与角色按影响 N/A；高风险跨模块、安全或迁移走完整流程。轻量发现新增行为或风险升级时升级。以下建轮要求适用于普通/完整流程。

## 三轨目录

| 目录 | 用途 | 生命周期 |
| --- | --- | --- |
| `docs/baseline/` | 现行仍有效的产品 / 交互 / 架构 / 质量 / 运维 | **只保留一份**，持续演进 |
| `docs/initiatives/<MVP-x.y>/` | 待评审 / 进行中的本轮需求 | 收口后迁入 releases 并清理 |
| `docs/releases/<MVP-x.y>/` | 已完成版本冻结快照 | **只增不改**（勘误仅 `ERRATA.md`） |

模板：`docs/initiatives/_template/`（含 `STATUS.md`、`IMPACT.md`、`OPEN-QUESTIONS.md`、`HANDOFF.md`）。

## 状态与放置

| 状态 | 放置 | `STATUS.md` |
| --- | --- | --- |
| 待评审 | `initiatives/<ver>/`（`product/` `design/` `specs/` `reviews/`） | `draft` / `in_review` |
| 进行中 | 同上；已批准但尚未验收并生效的方案继续留 initiative | `in_progress`；另记当前子阶段 |
| 取消 / 延期 | 保留 initiative、审批历史和处置依据，不冒充已完成 release | 暂停处置记 `cancelled` / `deferred`，附恢复条件 |
| 已完成归档 | `releases/<ver>/`（`DELIVERY.md` + `specs/` + `reviews/` + `misc/`） | `shipped` 后清理 initiative |

## 硬规则

1. **过程件不进 baseline**：单次 T* 规格、联评全文、任务勾选历史、临时草稿 → initiative 或 release，禁止堆进 `baseline/`。
2. **baseline 不复制进 release**：release 写 **commit 指针**（见该版 `README.md`），不整包拷贝 00–07。
3. **开放项唯一表**：现行开放项只维护 `docs/baseline/architecture/OPEN-ITEMS.md`；关闭则从表删除并在对应 release 留痕。
4. **收口必交付**：`releases/<ver>/DELIVERY.md`（已实现 / 未实现）+ commit 指针 + 回写开放项；未完成不得宣称版本收口。
5. **同时进行中的 initiative ≤ 2**；超出须北辰裁剪或合并。
6. **发现需求 / 架构 / 安全决策变化**：暂停受影响实现，先在 initiative 记录差分并交主调度核对原审批 revision 与范围；需重新授权时先过门禁，再继续编码。
7. **禁止**恢复旧树：`docs/产品文档/`、`docs/归档/`、根级「文档索引 / 本轮交付说明」等已废弃路径；新链接一律走三轨。
8. **baseline 仅记现行**：方案获批不等于生效；只有验收通过且已在声明范围实际生效的长期结论才回写，STATUS 留验收、生效环境/版本/范围及证据。部分生效只回写对应部分；取消、延期、未实现内容不得提前覆盖现行基线。
   **实施权威**：在明确批准范围内，获批 initiative 设计/契约增量优先于 baseline；未涉及部分沿用 baseline。草案不获得该优先级，冲突只核对相关授权，不把正常获批增量重新当作待审批事项。
9. **审批可恢复**：STATUS 持久化当前子阶段、审批原话/证据指针、获批文档路径/revision/范围、下一角色与唯一下一动作。历史追加不覆盖；改稿不得让旧授权自动覆盖新增范围。
10. **问题可追溯**：OPEN-QUESTIONS 已决项不得删除或复用 ID；保留 ID、结论、依据。长历史可归档，但原账本保留逐 ID 可检索索引与精确指针；显式 reopen 追加授权依据，保留旧决议。
11. **串行账本**：STATUS / IMPACT / OPEN-QUESTIONS / HANDOFF / packets/<task>.json 仅当前指定 writer 写入；其他角色提供差分。交接完成再更换 owner；并行独立产物所有权不重叠。
12. **按需 packet**：正式交接/长文使用独立 manifest，高频代码只传路径和必要片段，小任务可无 manifest。包层 `stage/task/revision/instructions/files`；文件项 `path/start/end`，行号为 1-based 闭区间。`source=approved`（默认）使用整文件字节 `sha256`；`source=working` 使用选中行 UTF-8 内容 `fragment_sha256`，两种指纹互斥。revision 是批准修订，指纹须实算；具体选行算法见 context-budget。运行 `.codex/scripts/check_context.py --packet <路径>`，`--emit` 只输出校验片段。正常代码或指纹变化刷新清单即可，不重建代理或重新审批；实际批准范围、阶段、任务边界变化或预算耗尽才交接重建。
13. **问题分层**：open 总数不限，完整问题落盘；当前对话聚焦 ≤5，按任务依赖判定 blocker，不能因数量暂停无依赖任务。实现中的非 blocker 记录后留待合适阶段，不扩大当前范围。

## 角色职责（文档）

| 角色 | 文档义务 |
| --- | --- |
| 北辰 | 提供开/关 initiative、范围、门禁建议；写 DELIVERY；受委派担任唯一 writer 时记录账本，否则交差分 |
| 流光 / 丹青 | 增量进 `initiatives/.../design/`；验收并生效后回写 `baseline/interaction/`。视觉权威为 [DESIGN.md](../../docs/baseline/interaction/DESIGN.md) |
| 穹顶 | ADR / 00–07 方案与过程拆分进 initiative `specs/`；验收并生效后将长期结论回写 `baseline/architecture/` |
| 灵枢 / 镇岳 / 云舟 | 规格与评审进 initiative `specs/` 或 `reviews/`；收口迁入 release |
| 玄武 / 织梦 | 只读任务必要契约与代码片段；正式交接/长文使用 Stage Packet，不私建平行文档树。视觉使用获批 initiative 增量及未涉及部分的 [DESIGN.md](../../docs/baseline/interaction/DESIGN.md) |
| 明镜 | 质量结论进 initiative/release `specs/`；不替代 DELIVERY 产品口径 |

## 新开一轮检查清单

1. 复制 `_template/` → `docs/initiatives/MVP-x.y/`
2. 指定 writer 填写 `STATUS.md`（含 writer、子阶段与唯一下一动作）+ **先写** `IMPACT.md`（获批增量/触及 baseline 精确指针、继承 OPEN-ITEMS、参与角色）+ 初始化 `OPEN-QUESTIONS.md`；仅正式交接/长文建立 `packets/<task>.json`。收集期保持 `draft`，北辰经主调度与用户沟通
3. **用户明确结束收集** → 进入评审（`in_review`）；按 IMPACT 点名角色；各角色评审后北辰须征求用户意见；用户有意见则改稿并重评
4. **用户明确告知评审通过** → writer 记审批原话/证据、获批 revision/范围后置 `in_progress`；方案留 initiative，进入技术设计，满足开发准入后实现；交接用 HANDOFF 短卡（模板 ≤30 行；填写后 ≤40 行、2400 字符）
5. 验收并生效后按实际范围回写 baseline；收口：DELIVERY + commit 指针 + OPEN-ITEMS → 迁入 `releases/MVP-x.y/` → 删除或清空该 initiative。取消/延期保留 initiative 并记录处置，恢复前核对授权

上下文预算详见 `.codex/rules/context-budget.md`。

> 门禁细则见 `.codex/agents/beichen-product-manager.toml`「用户门禁」；主会话与北辰均不得自行跳过。
