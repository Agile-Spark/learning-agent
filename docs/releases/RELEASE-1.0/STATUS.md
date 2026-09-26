# STATUS · RELEASE-1.0

| 字段 | 值 |
| --- | --- |
| 版本 | RELEASE-1.0（用户指定名称） |
| 状态 | `accepted`；用户已确认验收，本次不发布 |
| 流程档位 | 完整：跨前后端、Agent、数据与安全边界 |
| 当前子阶段 | 本地 dev 需求验收完成；2026-09-26 已归档，本次不执行发布 |
| 唯一账本写入者（writer） | 主调度 `/root` |
| 开始日期 | 2026-09-23（本轮需求记录） |
| 目标一句话 | 打通可恢复、可控的 Classroom Agent，同时约束模块依赖 |
| 下一角色 / 唯一下一动作 | 无发布任务；后续发布须另行授权 |

## 审批与生效账本

| 门禁 / 决议 | 结果 | 原话与证据 | 获批范围 |
| --- | --- | --- | --- |
| 课堂六项体验方向 | 技术讨论稿记录为已同意；原始用户消息指针待补 | [Classroom 草案 §21.2](./specs/Classroom-Agent-技术架构重设计-LangGraph与运行时Harness.md)；其旧 product 引用此前缺失 | 仅表中六项方向；不等于整体需求批准 |
| 本轮范围决议 | 已收到用户答复，尚未结束收集 | 2026-09-23 用户原话及后续答复：Practice/Learning 同迁；首版仅固定代码快照审批并支持后期扩展；全站 v1 迁移后移除；本版不迁移历史且允许清空相关早期数据 | R10-06、R10-08、R10-10～R10-11；R10-09 改为 Out |
| 产品评审 | 已按意见修订，待用户通过 | [北辰-产品评审差分](./reviews/北辰-产品评审差分.md) | 审批语义、数据清理门槛、全站新入口矩阵、Practice/Learning 回归验收已补 |
| 架构评审 | 建议修订后通过 | 角色回传差分（2026-09-23） | 全站 v1 移除与 Classroom Agent 边界一致；实施前需新 ADR/API/数据处置方案 |
| 安全评审 | 安全条件未满足，纳入技术设计验收 | [镇岳-安全评审差分](./reviews/镇岳-安全评审差分.md) | 审批不可重放、清理审计、删除/冻结竞态、v1 负向验证 |
| 测试评审 | 评审暂不通过，纳入技术设计/实现验收矩阵 | [明镜-测试评审差分](./reviews/明镜-测试评审差分.md) | 全站入口、Practice/Learning 回归、Classroom 状态、审批和历史清理 |
| 需求评审通过 | 已通过，2026-09-23 | 用户原话：“评审通过” | [需求草案](./product/北辰-RELEASE-1.0-需求收集草案.md) `draft-2026-09-23-0.4`；R10-01～R10-11（R10-09 为 Out） |
| 技术设计草案 | 已提交，待联评 | [穹顶-RELEASE-1.0-技术设计任务卡与ADR](./specs/穹顶-RELEASE-1.0-技术设计任务卡与ADR.md) | ADR-01～04；T1～T6；设计不等于开发准入 |
| 技术设计联评 | 未通过开发准入，待修订 | [镇岳](./reviews/镇岳-技术设计安全联评.md) · [明镜](./reviews/明镜-技术设计测试联评.md) · [云舟](./reviews/云舟-技术设计运维联评.md) | 审批/沙箱边界、测试契约、Worker 持久化、清理与回滚 |
| 技术设计联评复核 | 设计层有条件开发准入，2026-09-23 | [技术设计联评收口](./reviews/技术设计联评收口.md)；镇岳、明镜、云舟三方复核差分 | 仅 T1～T6 开发准入；功能、AC、staging/发布尚未验收 |
| 开始实施 | 已授权，2026-09-23 | 用户原话：“开始实施” | 按获批 R10-01～11、ADR-01～04、T1～T6 分切片实现；当前 T1 |
| T1 阶段收据 | 后端映射完成、前端运行切换待 T2/T5 | [玄武映射](./specs/玄武-T1-接口映射.md) · [织梦映射](./specs/织梦-T1-前端接口映射.md) | 55/55 旧操作有映射；49 非课堂 v2 已挂载，课堂 6 项待语义切换；后端质量通过，前端 build 受环境权限阻断 |
| T2/T3/T4 实现切片 | P0 核心已落地，未验收 | 后端代码、0007～0012 迁移；`backend/tests/test_classroom_t2_jobs.py`、`backend/app/workers/handlers/classroom_sandbox_dispatch.py`、`backend/app/adapters/db/transaction.py` | PG Job/Outbox、fencing、审批账本、一次消费 token、Sandbox outbox 租约、Worker 固定快照派发、内部结果摄取、固定快照只读 Port、共享 PG 跨模块事务协调、业务公开接口和授权版本已落地；当前 Practice 快照仍为进程内存储，真实跨进程存储、沙箱和 staging 验证未完成；后端质量 535 passed/36 skipped |
| T5 全站切换 | 前后端代码已切 v2，运行验收中 | `frontend/lib/api/`、`frontend/next.config.ts`、`backend/app/api/v2/` | 浏览器统一 `/api/backend`，后端仅挂 v2；前端 lint（仅既有 warning）、typecheck、97 单测、课堂 E2E 5 项、Webpack 构建通过；标准 Turbopack 构建受当前环境 EPERM 阻断 |
| T1 全站 v1 cutover | 代码与冻结契约已更新，发布负向矩阵待跑 | `backend/openapi/openapi.yaml`、`backend/tests/contract/test_v1_retired_matrix.py` | 运行路由 v2 66、v1 0；旧协议测试归档；旧 v1 55 项负向测试通过；后端门禁 502 passed/36 skipped、Ruff/Mypy/依赖门禁通过，`.local/codex/backend-ob9g03ea.log` |
| Q-10 节点投影 | 已接线，PG/E2E 仍待验 | `backend/app/modules/learning/public.py`、`backend/tests/test_release10_learning_binding.py` | 确认课纲固定个人版本及首节点；Goal 投影当前节点；Classroom 建 thread 重验目标属主和版本；定向 19 项通过 |
| PG 迁移与并发 | 本地真实 PG 通过，staging 待验 | `backend/alembic/versions/0008_release10_classroom_approvals.py`、`backend/tests/test_classroom_t2_jobs.py` | 修正超长 Alembic revision；临时 PG 升级到 0009、8 路首次建线程唯一、Job/删除屏障等 25 项通过；临时实例已停止清理 |
| 会话撤销重验 | REST/SSE 已接入，Worker 与 staging 竞态待验 | `backend/app/core/auth.py`、`backend/app/api/v2/classroom_sse.py`、`backend/tests/test_auth_session.py` | 普通停用会话返回 401；删除冻结会话仍由写屏障返回 409；SSE 在会话吊销后停止；定向回归与全量门禁通过 |
| v1 负向矩阵 | 后端 55 项通过，代理与 Worker 入口待验 | `backend/tests/contract/test_v1_retired_matrix.py` | 冻结 v1 契约所有 55 个方法均在匿名和登录态返回 404，零 Goal/Thread 写入 |
| 结束收集（初始记录） | 已由后续决议覆盖 | 无 | 见下方已确认记录 |
| 结束收集 | 已确认，2026-09-23 | 用户原话：“需求收集结束” | 本轮需求草案 `draft-2026-09-23-0.3`；进入需求评审 |
| 需求评审通过（初始记录） | 已由后续决议覆盖 | 无 | 见上方已确认记录 |
| 需求验收 | 已通过，2026-09-25 | 用户原话：“已经验收，本次不需要发布，修改需求状态” | 本轮已批准并实现的 RELEASE-1.0 需求；验收环境为本地 dev |
| 发布决议 | 本次不发布，2026-09-25 | 同上 | 不执行部署、公开灰度或发布门禁；不标记为 `shipped` |
| 归档决议 | 已归档，2026-09-26 | 用户原话：“RELEASE-1.0 归档” | 文档迁入 `docs/releases/RELEASE-1.0/`；交付范围及参考 HEAD 见 DELIVERY |
| 后续页面调整 | 需求范围待确认 | 用户提出 Dashboard 与历史目标列表调整 | 不纳入本轮验收结论，另行确认范围后推进 |

本轮获批 revision 为 `draft-2026-09-23-0.4`。获批范围：Classroom 可恢复 Run、固定代码快照人工审批、Classroom/Practice/Learning 模块迁移、全站 v1 入口与兼容层移除；历史 thread 迁移为 Out，允许按范围清理早期历史。技术设计完成三方设计层复核；进入开发不等于发布验收。不得扩大审批动作或恢复历史迁移。

## 上下文入口

| 文件 | 用途 |
| --- | --- |
| [产品需求草案](./product/北辰-RELEASE-1.0-需求收集草案.md) | 本轮候选范围与验收 |
| [IMPACT](./IMPACT.md) | 现状、权威指针与参与角色 |
| [OPEN-QUESTIONS](./OPEN-QUESTIONS.md) | 当前未决与历史结论 |
| [HANDOFF](./HANDOFF.md) | 收集阶段短卡 |
| [收集 packet](./packets/collection-scope.json) | 长讨论稿的已校验片段入口 |

用户已确认本轮需求在本地 dev 验收通过，并授权归档；本次不发布。`accepted` 表示需求验收完成，不等同于 `shipped` 或生产发布。文档与历史实施证据已迁入 releases，交付边界见 DELIVERY。上表早期“待验收”记录为历史阶段收据；本次未独立复跑测试或补充技术证据。
