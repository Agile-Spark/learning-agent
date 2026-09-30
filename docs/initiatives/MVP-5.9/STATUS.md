# STATUS · MVP-5.9 Goal 交互优化

| 字段 | 值 |
| --- | --- |
| 版本 | MVP-5.9 |
| 状态 | `in_progress` |
| 负责人 | 北辰 / 主调度 |
| 流程档位 | 完整：跨前后端、状态机、Agent 配额与学习数据契约 |
| 当前子阶段 | 测试/发布准备 |
| 唯一账本写入者（writer） | 主调度 |
| 写入权交接 | 暂无 |
| 下一角色 / 唯一下一动作 | 明镜 / 按当前代码口径完成最新路径的安全与产品验收 |
| 暂停处置 | 无 |
| 开始日期 | 2026-09-29 |
| 目标一句话 | 统一 goal 创建、确认、学习进度与大纲展示的闭环交互 |

## 审批与生效账本

| 门禁 / 决议 ID | 结果与日期 | 审批人及原话 | 可检索证据指针 | 获批文档路径 + revision | 获批范围 / 排除项 |
| --- | --- | --- | --- | --- | --- |
| 结束收集 | 通过，2026-09-29 | 用户：“结束需求收集” | 当前会话 | `OPEN-QUESTIONS.md` Q-01 至 Q-21 的收集决议；`product/goal交互优化需求草案.md` review-1 为整理稿 | 收集范围锁定，进入需求评审；review-1 尚未获批 |
| 需求评审通过 | 通过，2026-09-29 | 用户：“需求评审通过，进入技术设计” | 当前会话 | `product/goal交互优化需求草案.md` review-3，sha256:3bc9197110e6cc6898d1c06d48cc4ced70a3b65f59fd1f761c471d600e863dc2 | Q-01～Q-27 已决范围；进入技术设计，尚未授权实现或宣告生效 |
| Q-28 补充决议 | 通过，2026-09-29 | 用户选择：“允许补填一次学习主题，不计入普通追问，再生成大纲” | 当前会话 | `product/技术设计阶段补充决议.md` addendum-1，sha256:48b00f70844f3e26f0f0175e9562d601d419b124e4b7be22168756664a55dc8d | 仅 13 次用尽且无主题的单次补填边界；不改动 review-3 原文；尚未授权实现 |
| Q-36 技术配置指令 | 已记录，2026-09-29 | 用户：“涉及到次数先配置在 env 中（例如 10,13,5），不要代码中写死” | 当前会话 | `specs/goal技术设计.md` ADR-3；`backend/.env.example` | 交互次数配置与策略快照；不改变 review-3 已批准数值，尚未实现接线 |
| 进入实现 | 通过，2026-09-29 | 用户：“进入实现任务” | 当前会话 | `reviews/技术设计复核收口.md`、`specs/goal技术设计.md` | 授权按 T1～T8 实施 review-3、Q-28、Q-36；运行验证和发布门禁仍须完成 |
| 验收并生效 | 待确认 | | | | |

## 2026-09-30 执行增量

- T1：历史裁决 dry-run 已真实执行校验并回滚，报告 `would_apply/blocked`；`--apply` 遇阻断退出 2；source hash、计数、主题来源和结构性 issue 均强制核对，重复执行幂等。
- T7：owner scope、durable hydration、Goal worker、Classroom/Dependency worker 已接入；PostgreSQL `0018_mvp59_owner_rls` 在隔离库以非超级用户验证 owner 可见、跨 owner 拒写、空 owner fail-closed 和 PUBLIC claim 无权限（1 passed）。
- T7/T8：快照列表 PostgreSQL 路径已调用受限全局容量函数，仅返回 bytes 汇总；Ruff/mypy 通过；后端质量门禁 755 passed、39 skipped，日志 `.local/codex/backend-l37nvlbk.log`。
- 前端：`yarn test` 123 passed、typecheck、lint、`yarn build` 均通过；MVP-5.9 Playwright 四条关键流程通过。
- 当前开发口径：项目尚无正式运行版本，旧 DELETE 切流、旧 worker 混合版本、备份恢复、RPO/RTO、灰度发布均移出本轮验收门禁；后续有运行环境再单独建立发布演练。
- 当前仍需验证：以最新代码路径完成软删除/owner/fencing/RLS、快照容量上限与清理、CSRF、固定 Agent 样本和前端关键流程验收；容量项本轮验证拒绝边界和清理逻辑，不宣称生产压测结果。

## 上下文入口

| 文件 | 用途 |
| --- | --- |
| [IMPACT.md](./IMPACT.md) | 影响面与参与角色 |
| [OPEN-QUESTIONS.md](./OPEN-QUESTIONS.md) | 收集期阻塞问题 |
| [product/goal交互优化需求草案.md](./product/goal交互优化需求草案.md) | 用户原始需求的结构化草案 |
| [product/技术设计阶段补充决议.md](./product/技术设计阶段补充决议.md) | Q-28 用户补充裁决 |
| [reviews/需求联评差分.md](./reviews/需求联评差分.md) | 五方评审差分与阻断项 |
| [specs/goal技术设计.md](./specs/goal技术设计.md) | 架构、数据、接口、迁移与任务门禁 |
| [specs/实现任务卡.md](./specs/实现任务卡.md) | 实现所有权、依赖、进度与验证 |
| [specs/goal-agent设计.md](./specs/goal-agent设计.md) | Agent、配额、结构化输出与评测 |
| [design/goal交互技术规格.md](./design/goal交互技术规格.md) | 页面状态、恢复、TimeLine 与交互验收 |
| [reviews/技术设计复核收口.md](./reviews/技术设计复核收口.md) | 安全、运维、测试设计层差分结论与剩余运行门禁 |
| [HANDOFF.md](./HANDOFF.md) | 当前阶段交接短卡 |
