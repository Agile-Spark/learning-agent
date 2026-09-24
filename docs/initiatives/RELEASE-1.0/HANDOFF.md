# HANDOFF · RELEASE-1.0 实现

- 状态：`in_progress`；需求与技术设计开发准入已获用户确认，AC、staging 和发布未验收。
- 唯一账本写入者：主调度 `/root`；获批产品修订 `draft-2026-09-23-0.4`，见 `STATUS.md`。
- 范围：可恢复 Classroom Run、固定代码快照人工审批、Classroom/Practice/Learning 模块迁移、全站 v1 移除；历史迁移 Out。
- 权威设计：`specs/穹顶-RELEASE-1.0-技术设计任务卡与ADR.md` ADR-01～04、T1～T6；开放问题见 `OPEN-QUESTIONS.md`。
- 已完成：T1 55/55 旧操作映射；后端仅挂 v2 路由，旧协议测试归档，OpenAPI 已重新导出；前端统一 `/api/backend` 并移除双 rewrite。
- 已完成：T2 PG Job/Outbox、租约/fencing、审批账本和 GET/decision；T3 固定快照只读 Port，沙箱新作业默认关闭；T4 Learning/Identity/Project/Data Rights 公开接口与授权版本。
- 已完成：T5 Classroom v2 thread/Run/消息/SSE/取消；确认课纲固定个人版本和当前节点，Goal 投影给前端，建线程重验属主与版本（Q-10 关闭）。
- 验证：后端门禁 502 passed/36 skipped，Ruff/Mypy/依赖门禁通过，`.local/codex/backend-ob9g03ea.log`；旧 v1 55 项负向回归通过；前端 typecheck、97 单测、课堂 E2E 2 项、Webpack 构建通过。
- 环境限制：标准 Turbopack build 因创建进程/绑定端口 EPERM 失败；真实 PG 已在临时实例完成迁移与并发验证，staging PG/Redis 和沙箱故障测试未运行。
- 仍阻断：审批一次消费/dispatch token/内部结果摄取与沙箱硬隔离（Q-07）、PG 并发线程创建（Q-08）、冻结/删除/会话吊销三处重验（Q-09）、跨模块 PG UoW、清理 dry-run/审计和完整 v1 负向矩阵。
- 下一唯一动作：玄武接通审批一次消费与受控派发，再由明镜验证故障路径；沙箱硬限值实证前执行入口保持关闭。
- 不得恢复历史迁移、扩大审批动作、保留 v1 兼容运行路径或宣称已发布。
