# HANDOFF · RELEASE-1.0 实现

- 状态：`in_progress`；需求与技术设计开发准入已获用户确认，AC、staging 和发布未验收。
- 唯一账本写入者：主调度 `/root`；获批产品修订 `draft-2026-09-23-0.4`，见 `STATUS.md`。
- 范围：可恢复 Classroom Run、固定代码快照人工审批、Classroom/Practice/Learning 模块迁移、全站 v1 移除；历史迁移 Out。
- 权威设计：`specs/穹顶-RELEASE-1.0-技术设计任务卡与ADR.md` ADR-01～04、T1～T6；开放问题见 `OPEN-QUESTIONS.md`。
- 已完成：T1 55/55 旧操作映射；后端仅挂 v2 路由，旧协议测试归档，OpenAPI 已重新导出；前端统一 `/api/backend` 并移除双 rewrite。
- 已完成：T2 PG Job/Outbox、租约/fencing、审批账本和 GET/decision；P0 已补审批一次消费、固定快照 dispatch token、Sandbox outbox 租约、独立 Worker 派发、内部结果摄取和结果幂等归档；T3 固定快照只读 Port，沙箱新作业默认关闭；T4 Learning/Identity/Project/Data Rights 公开接口与授权版本。
- 已完成：T5 Classroom v2 thread/Run/消息/SSE/取消；确认课纲固定个人版本和当前节点，Goal 投影给前端，建线程重验属主与版本（Q-10 关闭）。
- 验证：后端门禁 535 passed/36 skipped，Ruff/Mypy/依赖门禁通过；旧 v1 55 项负向回归通过；审批消费/结果摄取与跨模块事务回滚定向回归通过；前端 lint（仅既有 warning）、typecheck、97 单测、课堂 E2E 5 项、Webpack 构建通过；标准 Turbopack 构建受当前环境 EPERM 阻断。
- 环境限制：标准 Turbopack build 因创建进程/绑定端口 EPERM 失败；真实 PG 已在临时实例完成迁移与并发验证，staging PG/Redis 和沙箱故障测试未运行。
- 仍阻断：真实沙箱硬隔离与 CPU/内存/磁盘/进程限制证据（Q-07）、Practice 固定快照的真实跨进程存储、staging Worker 凭证与 dispatch/result ingest 验证、真实 staging PG 跨模块 UoW 与并发线程创建（Q-08）、冻结/删除/会话吊销三处 Worker 竞态（Q-09）、清理 dry-run/审计和完整 v1 代理/Worker 负向矩阵。
- 下一唯一动作：云舟/镇岳完成 staging 沙箱硬限制与 Worker 凭证验证，明镜随后验证审批重放、token 错绑、结果迟到和删除冻结故障路径；实证前执行入口保持关闭。
- 不得恢复历史迁移、扩大审批动作、保留 v1 兼容运行路径或宣称已发布。
