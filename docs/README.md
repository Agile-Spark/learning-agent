# LearningAgent 文档

| 项目 | 内容 |
| --- | --- |
| 现行收口版本 | **MVP-5.5**（本地验证收口；**不**对外公开灰度；**不**宣称工程 `ready_to_ship` 或生产身份） |
| 交付结论 | [releases/MVP-5.5/DELIVERY.md](releases/MVP-5.5/DELIVERY.md) |
| 开放项 | [baseline/architecture/OPEN-ITEMS.md](baseline/architecture/OPEN-ITEMS.md) |

## 目录怎么用

| 目录 | 放什么 | 生命周期 |
| --- | --- | --- |
| [`baseline/`](baseline/) | 现行仍有效的产品 / 交互 / 架构 / 质量 / 运维 | 持续演进（只保留一份） |
| [`initiatives/`](initiatives/) | 待评审 / 进行中的需求版本 | 收口后迁入 releases 并清理 |
| [`releases/`](releases/) | 已完成版本冻结快照 + commit 指针 | **只增不改** |

版本命名：**MVP-x.y**（惯例）。模板见 [`initiatives/_template/`](initiatives/_template/)。本轮进行中例外：用户指定 [`initiatives/RELEASE-1.0/`](initiatives/RELEASE-1.0/)。

## 快速入口

### baseline（现行）

- 产品：[产品设计 2.0](baseline/product/AI%20Learning%20Agent%20产品设计%202.0.md) · [MVP 拆解](baseline/product/AI%20Learning%20Agent%20MVP%20需求拆解与优先级.md) · [北辰决议 2026-09-16](baseline/product/北辰-产品待确认项决议-2026-09-16.md) · [MVP-5.1 决议纪要](baseline/product/北辰-MVP-5.1-产品决议纪要-2026-09-17.md) · [MVP-5.5 产品决议](baseline/product/北辰-MVP-5.5-产品决议.md)
- 交互：[架构 5.0](baseline/interaction/AI%20Learning%20Agent%20最终交互架构%205.0.md) · [视觉规范 DESIGN.md](baseline/interaction/DESIGN.md) · [原型说明](baseline/interaction/AI%20Learning%20Agent%20个人中心与二级课堂原型%205.0%20说明.md) · [RP HTML](baseline/interaction/rp/)
- 架构：[00](baseline/architecture/00-总体架构设计.md) → [01](baseline/architecture/01-Agent与学习状态架构.md) → [02](baseline/architecture/02-API事件与数据架构.md) → [06](baseline/architecture/06-前端架构.md)/[07](baseline/architecture/07-后端架构.md) → [03](baseline/architecture/03-安全隐私与沙箱架构.md)/[04](baseline/architecture/04-部署可靠性与测试设计.md) · [开放项](baseline/architecture/OPEN-ITEMS.md)
- 质量 / 运维：[契约测试](baseline/quality/T0.2-契约测试说明.md) · [可观测性](baseline/ops/T0.3-可观测性骨架.md)

### releases

- [MVP-5.5](releases/MVP-5.5/README.md)（现行收口 · 账号 / 流式 / 视觉）
- [MVP-5.4](releases/MVP-5.4/README.md)（诊断 / 课纲 / 真执行）
- [MVP-5.3](releases/MVP-5.3/README.md)（N-05～N-08）
- [MVP-5.2](releases/MVP-5.2/README.md)（N-01～N-04）
- [MVP-5.1](releases/MVP-5.1/README.md)
- [MVP-5.0](releases/MVP-5.0/README.md)

### initiatives

- **进行中（`in_progress`）**：[RELEASE-1.0](initiatives/RELEASE-1.0/) · [STATUS](initiatives/RELEASE-1.0/STATUS.md)（正式产品完善 · A+B · Classroom 打透 · 阶段 ① 技术设计）
- 归档占位：[MVP-5.6](initiatives/MVP-5.6/README.md) → 已迁 [RELEASE-1.0](initiatives/RELEASE-1.0/)
- 已收口指针：[MVP-5.5](initiatives/MVP-5.5/README.md) → [release](releases/MVP-5.5/README.md)
- 已收口指针：[MVP-5.4](initiatives/MVP-5.4/README.md) → [release](releases/MVP-5.4/README.md)
- 已收口指针：[MVP-5.3](initiatives/MVP-5.3/README.md) → [release](releases/MVP-5.3/README.md)
- 新开请复制 `_template/` → `initiatives/MVP-x.y/`（或用户指定版本名；同时进行中建议 ≤ 2）

## 规则（防再乱）

团队统一使用 Codex，强制约束见 **`.codex/rules/docs-requirements-lifecycle.md`** 与 `.codex/TEAM.md`。历史发布快照和验证记录中的 `.cursor/` 命令仅作为当时的执行证据保留；当前检查入口为 `python3 .codex/scripts/run_quality.py backend|frontend|team`（选择一个范围，合并/发布加 `--force`）。

1. 过程件（单次规格 / 联评全文 / 勾选历史）**不进** `baseline/`。
2. `releases/` 冻结；勘误只加 `ERRATA.md`。
3. 同时进行中的 initiative 建议 ≤2。
4. 收口必写 `DELIVERY.md` + commit 指针 + 回写 `OPEN-ITEMS.md`。
5. 先选档：轻量只读、明确修复既有行为、文档配置维护只需简短范围、所有权和验证，不强制 initiative/完整 PRD/packet；普通新功能保留需求双确认，产物按影响 N/A；高风险跨模块、安全或迁移走完整流程。新增行为或风险升级时升级。
6. 正式 initiative 使用 STATUS / IMPACT / OPEN-QUESTIONS / HANDOFF；每阶段在 STATUS 指定唯一 writer（默认主调度，可委派北辰），先交接再换 owner，其他角色只交差分，并行所有权不重叠。HANDOFF 模板 ≤30 行，填写后 ≤40 行且 ≤2400 字符；IMPACT ≤80 行且 ≤6000 字符。
7. 正式交接/长文使用独立 `packets/<task>.json`；高频代码只用路径和必要片段，小任务可无 manifest。包层 `stage/task/revision/instructions/files`，文件项 `path/start/end`（1-based 闭区间）；`source=approved`（默认）用整文件字节 `sha256`，`source=working` 用选中行 UTF-8 内容 `fragment_sha256`，两种指纹互斥，算法见 context-budget。revision 为批准修订，指纹实算。运行 `.codex/scripts/check_context.py --packet <路径>`；`--emit` 仅输出验证片段。
8. 获批 initiative 设计/契约增量在明确批准范围内优先，未涉及部分用 baseline；验收并实际生效后才回写。取消/延期保留审批和处置记录，不冒充已完成 release。
9. STATUS 持久化子阶段、审批原话/证据、获批 revision/范围与唯一下一动作。正常代码、片段或指纹更新不重建代理、不重新审批；实际批准范围、阶段、任务边界变化或上下文超预算才交接重建。
10. open 总数不限，完整问题落盘，当前对话聚焦 ≤5；按任务依赖判断 blocker，不因数量阻塞独立任务。已决保留 ID、结论、依据，归档仍保留索引。
