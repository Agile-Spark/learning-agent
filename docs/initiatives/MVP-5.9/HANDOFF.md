# MVP-5.9 当前交接 · 实现

- 状态：`in_progress` / 测试与发布准备；writer 为主调度；用户已明确“进入实现任务”，尚未验收或宣告生效。
- 获批依据：`product/goal交互优化需求草案.md` review-3，sha256:3bc9197110e6cc6898d1c06d48cc4ced70a3b65f59fd1f761c471d600e863dc2；Q-28 `product/技术设计阶段补充决议.md` addendum-1，sha256:48b00f70844f3e26f0f0175e9562d601d419b124e4b7be22168756664a55dc8d。
- Q-01～Q-28 产品边界已决；Q-29～Q-35 为安全/运维/测试差分，Q-36 为用户 env 配置指令，均已在技术契约中收口。完整账本见 `OPEN-QUESTIONS.md`；当前无待用户裁决问题。
- 主规格：`specs/goal技术设计.md`；Agent：`specs/goal-agent设计.md`；交互：`design/goal交互技术规格.md`。三份专项复核见 `reviews/技术设计安全复核.md`、`reviews/技术设计运维复核.md`、`reviews/技术设计测试复核.md`。
- 已定：六态与课堂原子入口、env 驱动的 10/13/5/1/1 策略及每 goal 快照、SyllabusDraftV1 扩展与冻结引用、软删除全写面屏障、旧同步永久删除隔离、在线回填/兼容只读回滚、稳定游标资源上限、完成门禁与历史异常处理。
- T1：已接存量隔离、异常清单、可重入回填、历史大纲/线程绑定及配额来源核对；人工裁决 CLI 默认 dry-run，`--apply` 才写入，校验 owner/checkpoint/source hash/计算版本并原子解除迁移隔离。
- T2/T3：env 策略快照、大纲版本、会话配额、Agent run、补题、确认/重试和课堂原子入口已接。旧 Goal 澄清、诊断、计划的所有 HTTP 写入口已在写入前拒绝，`GET /plan` 已改为无副作用读取；旧 `plan.generate` 队列不再被 API 或 Agent worker 领取。owner 404、配额/版本/状态不变和隔离 PostgreSQL 课堂并发回归已通过。
- T4/T6：软删除、归档、Goal 与 PG Classroom 阶段/owner 屏障、GoalProfile 同事务终态停写及 `GOAL_READ_ONLY` worker/提交出口已接；列表、详情、学习事实、自检、反馈、创建恢复和课堂入口已接。前端 123 tests、typecheck、lint、production build 和 MVP-5.9 Playwright 4 条流程均通过。
- 验证：最新后端完整门禁 **755 passed、39 skipped**，Ruff/mypy 通过；全新隔离 PostgreSQL 从空库迁移至 `0018_mvp59_owner_rls` 后，RLS/容量/学习/课堂/依赖/项目专项共 **52 passed**。前端 123 tests、typecheck、lint、build 和 Playwright MVP-5.9 **4 passed**。
- 未验证：真实历史数据分布、真实模型供应商及生产容量数据；这些不属于当前前期开发验收范围。生产部署演练同样延期。
- 当前代码风险：真实历史数据分布、真实模型供应商及生产容量数据尚未接入；旧 DELETE 实例、备份恢复、灰度和 RPO/RTO 不属于当前前期开发门禁。
- 本轮新增：后端质量门禁 755 passed、39 skipped；Ruff/mypy 通过；RLS 隔离库 0018 非超级用户验证 1 passed；快照全局容量受限函数已接入；dry-run 裁决已可审计回滚。
- 前端新增：123 tests、typecheck、lint、production build 通过；Playwright MVP-5.9 四条关键流程通过。
- 范围调整：用户确认项目处于前期开发、无正式运行版本；旧 DELETE 切流、旧版本灰度、备份恢复、RPO/RTO 和发布告警演练移出本轮门禁。兼容读取代码保留用于旧数据/迁移单测，不作为线上回滚承诺。
- 下一角色/唯一下一动作：明镜按最新代码路径完成软删除、owner/fencing/RLS、快照容量边界、CSRF、固定 Agent 样本和前端关键流程验收。
