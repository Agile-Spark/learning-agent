# 穹顶·RELEASE-1.0 技术设计任务卡与 ADR

| 项目 | 内容 |
| --- | --- |
| 文档性质 | 获批需求的实施前技术设计；initiative 过程件，非 baseline |
| 需求 revision | `draft-2026-09-23-0.4` |
| 设计状态 | 待安全、测试、SRE 联评后进入开发准入 |
| 权威输入 | `product/北辰-RELEASE-1.0-需求收集草案.md` R10-01～R10-11；R10-09 为 Out |
| 适用范围 | Classroom、Practice、Learning、Identity、Project/Assessment、Data Rights；全站 `/api/v1` 移除 |

## 1. 设计结论

采用单仓模块化单体和独立进程：Web、API、Agent Worker、Sandbox Worker。`/api/v2` 是唯一后端公共入口；浏览器只使用同源 `/api/backend`，由 Next rewrite 转发到 `/api/v2`。现有 `backend-v2`、`/api/v1`、旧 Classroom engine 与双写/回退路径在切换验收后删除。Classroom 使用持久 Run 和单一事件流；Practice、Learning 等业务不被改造成 Agent。

业务事实由各模块应用层提交，Agent 只能通过受限 Port 读取或提出动作。Runtime 负责 Run、租约、取消、审批等待、事件和恢复，不导入具体 Classroom 图。跨模块写入由用例层 Unit of Work 协调；禁止跨模块 ORM 表直写。

部署拓扑固定为 `Web → API → PostgreSQL/Redis`，`Agent Worker → PostgreSQL → Model Gateway/TeachingGraph`，`Sandbox Worker → 隔离执行器 → 内部结果摄取 API → PostgreSQL`。API 只执行鉴权、契约校验和短事务。PostgreSQL 的 `job/outbox`、Run、动作和租约是 API 与独立 Worker 的共同权威；Redis 只作唤醒/限流，丢通知后从 PostgreSQL 补读。Sandbox Worker 没有应用数据库凭证或写权限，只持沙箱供应商凭证与最小内部结果提交凭证。所有进程输出结构化日志和 OpenTelemetry span，生产公开灰度前仍受 baseline 身份、沙箱和数据权利门禁约束。

## 2. 模块边界与权威数据

| 模块 | 负责 | 对外公开接口 | 禁止 |
| --- | --- | --- | --- |
| `identity` | 注册、登录、会话、冻结、撤销、账号状态 | `IdentityService`、`SessionAuthenticator` | Agent 读取密码/凭证；业务模块自行解析 Cookie |
| `learning` | 画像、目标、诊断、课纲确认、当前学习投影 | `LearningService`、`CurriculumPort` | 写 Classroom Run 或直接操作 Practice 表 |
| `classroom` | thread、消息、教学节点、Run 受理/取消、事件投影 | `ClassroomService`、`RunControlPort` | 直接调用 LangGraph、Sandbox 或跨表提交 |
| `practice` | 代码编辑、不可变 snapshot、隔离执行、结果与资源限额 | `PracticeService`、`PracticeExecutionPort` | 以 Agent 文本判定通过；接受未绑定 snapshot 的执行 |
| `project/assessment` | 项目要求、阶段提交、评测与通过规则 | `ProjectService`、`AssessmentPort` | Agent 直接授予掌握/通过 |
| `data_rights` | 导出、用户删除请求、切换清理的范围冻结与审计 | `DataRightsService` | 将切换清理扩大到账户/公开课程；绕过冻结屏障 |
| `runtime` | Run/attempt、租约 fencing、预算、动作账本、审批等待、恢复 | `RuntimePort`、公共事件协议 | 硬编码业务规则或 Agent 类型 |
| `agents/classroom` | 教学图、Context、提示和受限动作提议 | `TeachingGraph` | 直接使用 ORM、全局 Store、任意工具 |

前端按 `features/{classroom,practice,learning,identity,project}` 聚合；Classroom 每 thread 只有一个 Session Store。公共协议 DTO 不暴露 ORM、LangGraph State、供应商事件或隐藏推理。

### 2.1 关键数据模型

| 实体 | 必要字段与约束 | 权威模块 |
| --- | --- | --- |
| `learning_goal` / `curriculum_binding` | `owner_user_id`、状态、确认版本、当前节点；确认版本不可由 Agent 改写 | learning |
| `classroom_thread` | `owner_user_id`、`goal_id`、`curriculum_version`、`active_run_id`、`event_head`；owner+goal 唯一 | classroom |
| `agent_run` / `agent_attempt` | `run_id`、intent/status、业务/图/工具版本、预算；attempt 有 lease、fencing token、checkpoint namespace | runtime |
| `classroom_message` / `classroom_event_journal` | message 唯一；thread 内 `seq` 连续且唯一；事件只追加 | classroom/runtime |
| `practice_snapshot` | `practice_id`、内容 hash、创建者、不可变版本；执行只能引用已存在 hash | practice |
| `agent_action` / `action_receipt` | `semantic_slot` 唯一、参数/资源版本 hash、execution token、结果状态；未知结果不可自动重派 | runtime/practice |
| `agent_approval` | actor、run/action、snapshot/参数 hash、业务/课程/授权版本、TTL、CAS version、consumed_at | runtime |
| `job` / `outbox` | job 类型、资源引用、状态、下次执行时间、lease/fencing token、attempt、幂等键；事务内登记，唯一约束防重复 | runtime/practice |
| `data_cutover` / `deletion_audit` | `cutover_id`、范围、冻结时刻、dry-run 与实际计数/校验和、操作者、结果 | data_rights |

所有跨模块引用只保存稳定 ID、版本或 hash；删除屏障通过 owner/冻结版本拒绝迟到写入。业务事实、动作收据和对应事件在一次用例事务内提交；LangGraph checkpoint 独立 schema，不能覆盖业务事实。

### 2.2 跨进程 Job/Outbox 与结果摄取

API 受理 Run/Practice 执行时，在同一个 PostgreSQL 事务内写业务意图、`job/outbox` 和公开事件；不得使用进程内 JobStore 作为非测试环境权威。Agent Worker 按 `FOR UPDATE SKIP LOCKED` 领取可运行 job，设置有限 lease 和单调 fencing token；续租、派发、终态、事件提交均核验 token。进程崩溃后过期 job 可由其他 worker 接管，但已派发沙箱动作先按 execution token 对账，未知结果标 `reconciling`，不重新执行。Outbox 至少一次投递，消费者依靠幂等键与唯一约束去重；Redis 通知丢失时轮询仍能完成。

Sandbox Worker 只接收签发给 `sandbox-worker` audience 的一次性执行令牌和受限代码快照引用；通过隔离执行器运行后，向独立内部结果摄取 API 提交 `action_id`、execution token、结果摘要与受限 artifact 引用。该入口使用服务身份和短时签名/mTLS 等等价双向认证，重验令牌绑定、owner 状态、删除屏障、action 状态和 fencing；仅摄取服务有最小业务写权。迟到/重复结果只记录或幂等返回，不重启旧图、不追加旧助手草稿。结果摄取失败由 Sandbox Worker 有界重试；超出期限由对账任务处理，不把未知结果当失败后自动重跑。

### 2.3 Model Output Contract Layer

模型输出格式作为独立基础能力治理，不并入 Learning、Classroom 或其他业务模块。公共包位于 `backend/app/contracts/model_outputs/`，只依赖 Pydantic 与标准库；不得依赖 FastAPI、ORM、Provider SDK、LangGraph、业务 Store 或具体 Service。业务层只声明 `ContractRef` 和映射器，不能传入 `parse_*` 函数、消费 raw dict 或让 Provider Adapter 进行角色级归一化。

Model Gateway 负责解析契约、计算不可变 schema hash、根据 `ProviderCapabilities` 编译 wire format、执行统一的 Pydantic 校验和一次有界修复，并向 application 返回 `ValidatedOutput`。Provider Adapter 只负责请求发送、响应抽取和 usage 映射。Fake、Recorded、Live 三类 Gateway 共用同一验证运行时，保证测试与生产返回相同的类型化结果。

契约以 `ContractRef(id, version)` 标识，版本和 schema hash 不可原地修改；不兼容变化必须注册新版本。契约定义至少声明 `format_kind`（`structured_json`、`text`、`tool_args` 或 `content_parts`）、`enforcement`（`strict`、显式允许的 `json_object` 或 `none`）、是否允许流式、是否可修复及字段边界。严格契约要求 Provider 支持 `json_schema + strict`；只支持 `json_object` 时必须在契约上显式允许，否则返回 `MODEL_STRUCTURED_OUTPUT_UNSUPPORTED`，禁止静默降级。未知契约、版本或 hash 不匹配均 fail-closed。

需要副作用或写入权威状态的结构化结果必须完整缓冲并校验后才能进入 application；可见文本流也必须在结束时完成最终契约校验，失败不得落库或宣称成功。错误统一区分 `MODEL_OUTPUT_INVALID`、`MODEL_OUTPUT_TRUNCATED`、`MODEL_CONTRACT_MISMATCH` 和 `MODEL_REPAIR_EXHAUSTED`，日志只记录契约 ref/hash、enforcement、错误路径、usage、延迟和 request ID，不记录原文、reasoning 或用户输入。

## 3. 唯一 API 入口和移除清单

### 3.1 新入口映射

后端统一前缀 `/api/v2`，路径保持业务语义但重新生成 OpenAPI `operationId` 和版本化 DTO。浏览器路径统一 `/api/backend/*`；不得再出现 `/api/backend-v2/*`。

| 旧 v1 路由组 | 新路由组 | 归属 |
| --- | --- | --- |
| `/auth/*` | `/api/v2/auth/*` | identity |
| `/me/*`（画像、积分、徽章、掌握、设置） | `/api/v2/me/*` | identity + learning 投影 |
| `/goals/*` | `/api/v2/goals/*` | learning |
| `/courses*` | `/api/v2/courses*` | learning/content |
| `/classroom/*`、`/goals/{id}/classroom/thread` | `/api/v2/classroom/*` | classroom + Run Control |
| `/practices*` | `/api/v2/practices*` | practice |
| `/goals/{id}/project*` | `/api/v2/goals/{id}/project*` | project/assessment |
| `/me/export`、`/me/deletion`、数据请求 | `/api/v2/me/data-rights/*` | data_rights |
| `/health/*`、内部 dependency jobs | `/api/v2/health/*`、`/api/v2/internal/dependency-jobs/*` | ops |

### 3.2 移除门禁

1. `main.py` 不再挂载 `api.v1`；`api/v1/`、旧 engine、旧 worker 路径和兼容 adapter 删除。无历史迁移脚本需要保留旧运行实现。
2. `next.config` 只保留 `/api/backend/:path* → /api/v2/:path*`；删除 `backend-v2` rewrite。
3. 前端 `lib/api/client`、Query hooks、SSE、SSR 统一调用 `/api/backend`；Next rewrite、反代、Compose healthcheck、OpenAPI、运维文档同步更新。源代码与活动契约不得含可达 `/api/v1`、`/api/backend-v2`、旧队列消费者、双写或隐藏 fallback 开关；归档证据可保留历史字符串。
4. 每个旧 `operationId` 建立新契约映射和回归用例；新入口逐组通过后才允许删除旧代码。禁止 v1/v2 双写，允许短暂只读对照但不得作为运行时回退。

负向矩阵按入口分别验证旧 REST 全方法、SSE、Next rewrite、SSR 内部 URL、反代直连、旧 job/worker 消费入口：匿名和已登录请求均返回 404 或明确退役的 410，不能 301/307 到新入口，也不能产生 Run、Job、事件、沙箱动作或数据写入。新入口逐项验证成功、未认证 401、跨用户隐藏 404、冻结/删除阻断、CSRF、幂等和 SSE 会话撤销；健康/内部 job 入口另验服务身份及非公开可达性。

## 4. Classroom Run 与固定快照审批契约

### 4.1 运行权威

核心实体为 `thread`、`run`、`attempt`、`message`、`action`、`approval`、`event(seq)`。受理、取消、终态提交均在同一 thread 锁和幂等键下完成；SSE 只读已提交 journal，断线以 snapshot + `after_seq` 恢复。Run 终态不等于课程完成、掌握或项目通过。

### 4.2 首版唯一副作用动作

`request_practice_execution` 的请求必须包含 `practice_id`、不可变 `snapshot_id/hash`、执行参数 hash、资源策略版本和课堂 thread/run。服务端重建 owner、goal、课程版本和授权版本，不信任浏览器传入的 owner/capability。

审批请求只由受信 Agent/Runtime 在 Run 内部创建，浏览器无创建任意 approval 的接口。对外契约：

```text
GET /api/v2/classroom/runs/{run_id}/approvals/{approval_id}
  -> approval_id, action_id, snapshot_hash, parameter_hash, expires_at, status=pending|approved|rejected|expired|consumed
POST /api/v2/classroom/runs/{run_id}/approvals/{approval_id}/decision
  {decision: approve|reject, expected_version} + Idempotency-Key + CSRF
  -> status=approved|rejected|expired|consumed
```

审批状态为 `pending → approved → consumed` 或 `pending → rejected/expired`；拒绝和过期是终态，不能再消费。审批绑定 actor、run、action、snapshot hash、参数 hash、业务/课程版本、授权版本和 TTL。决定与 Run/action 版本通过 CAS 提交；快照、参数、资源策略、账号状态、权限版本或 Run 状态变化均拒绝恢复并要求新审批。Worker 在领取任务、准备沙箱派发、结果回写前重验身份、会话/授权版本和删除屏障；冻结或撤销阻断后续副作用。

审批决定先落库；仅在 checkpoint 已确认等待且租约释放后恢复图。准备执行时，Runtime 在同一事务内 CAS 消费 approval、固定 `semantic_slot` 的 action、登记 dispatch outbox 与 execution token 的唯一标识；重试读取原收据，不得再签发不同执行意图。受信派发器在再次校验后使用该已登记标识签发短时 token，绑定 `sandbox-worker` audience、owner、run/action、snapshot/参数 hash、资源策略版本、过期时间与 nonce；Sandbox 拒绝过期、错绑和重放，nonce/执行标识有持久去重记录。外部执行与 PostgreSQL 不可能成为一个原子事务；沙箱供应商若不支持执行去重/查询，则结果未知进入 `reconciling`，不得自动重跑或声称 exactly-once。

首版只注册该动作；扩展点为版本化 `ActionDefinition`（schema、capability、资源上限、超时、幂等槽、审计字段），新增动作必须新增安全/测试评审和产品授权，不能通过任意工具名或客户端 `Command` 绕过。

### 4.3 沙箱安全策略

首版沿用当前可支持的固定语言运行环境；发布配置须列出明确语言/镜像 digest 与允许的标准库/依赖，其他语言返回不支持。每次执行使用一次性隔离环境、非 root、只读基础文件系统和临时工作目录；默认禁网，禁止访问宿主文件、进程、元数据端点与生产密钥，不传浏览器 Cookie 或用户 Token。限制 CPU、内存、磁盘、进程数、并发、运行时间、stdout/stderr 大小与 artifact 数量；超限终止并记录独立状态，输出截断仍保留审计摘要。初始本地上限沿用现有 `sandbox_timeout_seconds=30`、`sandbox_output_max_chars=2000`、用户并发 2、每日 50 次及全局每日 500 次；CPU/内存/磁盘/进程硬限制由镇岳与云舟在具体沙箱供应商配置验收前冻结，未能强制执行则该运行入口不可启用。沙箱结果只是执行事实，不能直接授予练习/项目通过。

## 5. 历史清理前置方案（不是迁移）

切换前由发布 runbook 创建一次性 `cutover_id`：仅允许明确列出的旧版本/租户，二次确认范围，停止新旧入口写入，冻结目标数据，排空或取消在途旧 Run，撤销旧 Worker 写权限并确认迟到回调屏障。清单按数据血缘覆盖旧 `classroom thread/message/checkpoint`、Practice 运行/快照/对象产物、关联 journal、draft、action、Redis 缓存/队列、向量记录、导出包及可识别日志/trace 引用；不存在的存储项记录 N/A 与核验依据。保留账号、公开课程、必要 Learning 事实和新架构种子数据。

清理操作必须有 dry-run 计数与校验和、操作者、时间、请求 ID、表/对象清单、失败重试和审计记录。**清理提交点**是 `cutover_id` 下所有目标存储删除/失效完成、实删计数与 dry-run 对账、迟到写屏障和新入口读面验证通过后写入不可变 `committed` 审计状态；任何一项失败保持冻结并标记 `incomplete`，不得开放新入口或宣称切换完成。提交点前可用 PG PITR 与对象版本备份恢复到冻结前快照，再重新执行清理；提交点后应用回滚只切 digest/配置，不做数据库 down，不恢复已清理历史。若灾难恢复使用清理前备份，必须先隔离、重新清理并验证，才能对用户开放。备份、供应商副本的保留期限单独记录，不宣称即时清空。切换后从空 Classroom/Practice 历史启动；不得生成伪造迁移事件或声称历史已迁移。

## 6. 依赖门禁、可观测性与验收

- Python import-linter/AST：`domain` 不得依赖 FastAPI、SQLAlchemy、LangGraph、全局 Store；`runtime` 不得导入 `agents.classroom`；模块不得导入彼此内部实现。
- 前端 ESLint：`ui` 不依赖 feature；feature 不读其他 feature 内部 Store；所有课堂实时状态只进 Session Store。
- 统一 `request_id → thread_id → run_id → attempt_id → action_id`；指标覆盖入口错误率、受理/排队/完成延迟、重复拦截、审批过期/重放拒绝、租约接管、Sandbox 未知结果、清理计数。
- AC-10：新入口逐组回归、旧入口负向 404、源码扫描无 v1/fallback、无双写。
- AC-09：批准/拒绝/过期/取消/快照变化/参数变化/未知结果均验证一次消费和不显示通过。
- AC-11：dry-run 与实际清理计数一致；在途处理、回写屏障、审计和保留范围可复核。
- 其余 R10-01～08 按产品 AC、故障注入、安全 IDOR/CSRF/撤销和本地 E2E 验收；公开灰度阻断仍沿用 baseline。

### 6.1 可执行夹具、阈值与证据

| 验证层 | 固定夹具/注入点 | 通过判据 |
| --- | --- | --- |
| API 契约 | 旧 `operationId`→新路由/DTO 清单；匿名、本人、他人、冻结、删除账号；重复 Idempotency-Key | 新入口响应及错误语义逐项匹配；旧路径 404/410 且 DB/job/event/sandbox 写入数均为零 |
| Classroom | 同一 thread 两次并发发送；断 SSE/重连；取消与完成竞争；求助先停；kill API/Worker 于受理前后、派发前后、checkpoint 前后 | 同键一个 Run/消息；thread `seq` 无缺口/重复；终态唯一；活动 slot 不并发；已发生副作用不重放 |
| 审批/沙箱 | 固定代码快照与 hash；批准、拒绝、过期、取消、改码/改参数/改权限；重复决定、token 重放、结果超时/迟到；无网与资源超限代码 | 只有有效批准派发一次；拒绝/过期/取消零执行；错误 token 拒绝；未知结果保留收据并进入 `reconciling`；越限不显示通过 |
| 模块与前端 | PG 真事务回滚；Practice/Learning/Identity/Project/Data Rights 回归；单 Session Store；离页与重进 | 失败不留半写；既有能力可用；快照+事件恢复无重复；审批状态键盘可达且可读 |
| 清理/发布 | 声明范围旧数据及排除项、在途任务、旧回调；dry-run、故障中断、重复 `cutover_id`、PITR/对象恢复 | 计数/校验和可复核；排除项仍在；失败保持冻结；提交后旧 ID 404、旧回调零写入；恢复演练不重新暴露已清理数据 |

设计默认运行阈值：Classroom 活动 Run 截止 120 秒，审批 TTL 600 秒，Sandbox 执行 30 秒；job lease 60 秒，续租间隔不超过 20 秒，过期后两个 lease 周期内由其他 Worker 发现并安全接管；事件 journal 保留 7 天，过期游标返回 410 并重取快照。这些是实现配置与故障测试的初始值，压测后可在已批准范围内调整，不能将测不出的目标标为通过。模型/沙箱成本按 Run 与 action 计数并设预算报警；SRE 在 staging 根据实测固定 p95 延迟、队列深度、失败率、RPO/RTO 告警阈值，本地开发准入不声称这些指标已达标。

证据统一写入本轮 `reviews/evidence/technical/`，按任务 `T1`～`T7` 分目录，至少包含：命令/环境与版本、镜像 digest、OpenAPI hash、脱敏请求/响应或事件 trace、Run/action/approval ID 的不可逆短指纹、断言结果、起止时间、操作者、失败与未运行项。原始用户输入、代码、密钥、完整 Token 和供应商凭证不得入库。测试报告汇总每条 AC 的 `pass/fail/not_run` 与证据路径；静态设计评审不填写 pass。

### 6.2 开发准入与 staging/发布门禁

开发准入要求：本设计的跨进程权威、Sandbox 结果摄取、审批令牌和 CAS、清理提交点、沙箱策略、模型输出契约及测试矩阵经镇岳/明镜/云舟复核；T1～T7 有明确所有权、依赖、接口和失败语义。代码实现尚未完成不阻止开始开发，但不得宣称 AC 已通过。

本地合并门禁要求：架构规则、API/Worker/沙箱/前端契约、故障与安全回归按影响范围通过；全站 v1 负向矩阵、清理 dry-run 与审计在切换前通过。staging/发布另要求真实 PG/Redis 和隔离沙箱、跨进程 crash/reclaim、镜像 digest、Worker 健康与 stop grace、迁移 ready、备份/PITR 和对象恢复演练、RPO/RTO/告警证据；Compose 中旧 `worker` 服务引用须改为 `agent_worker`/`sandbox_worker`，API 健康检查走 v2。公开灰度仍为 Out，现行 baseline 生产身份、真沙箱对抗和数据权利阻断不因此关闭。

## 7. ADR

### ADR-01：模块化单体，单一 `/api/v2` 入口

- **决定**：保留单仓和独立进程；全站统一 `/api/v2`，移除 v1 与浏览器双前缀。
- **理由**：满足同版模块迁移、可回归和本地部署；避免拆仓/微服务成本。
- **代价**：需要完整端点映射和一次性旧路由删除门禁。
- **拒绝方案**：保留 v1 fallback 或按业务拆微服务；会造成双写、边界漂移和回滚语义不清。

### ADR-02：业务事实与 Agent Runtime 分离

- **决定**：业务模块拥有事实和事务；Agent 只能通过 Port 提议动作；Runtime 拥有执行状态、journal、租约与恢复。
- **理由**：模型/图故障不应改写掌握、课纲或项目通过；恢复可按收据对账。
- **代价**：需要 UoW、动作账本和跨模块契约测试。

### ADR-03：审批绑定不可变固定快照且一次消费

- **决定**：审批绑定 snapshot/参数/版本/属主，CAS 消费；只开放 `request_practice_execution`。
- **理由**：满足 R10-06/R10-10，防止改码复用、越权和重复副作用。
- **代价**：代码或策略变化必须重新审批；未知外部结果只能对账。

### ADR-04：历史清理优先于切换，不做迁移

- **决定**：按声明范围冻结、排空/取消、审计后清理；新架构从空历史启动。
- **理由**：需求明确将历史迁移列为 Out，同时保留账号、公开课程和必要 Learning 事实。
- **代价**：用户失去被清理历史的续学能力；必须提供提示和可审计计数。

### ADR-05：独立 Model Output Contract Layer，严格优先且显式降级

- **决定**：新增独立的 `Model Output Contract Layer`。Pydantic 模型是模型输出的唯一运行时契约；Gateway 统一完成契约解析、Provider 能力协商、Structured Output 编译、校验和有界修复，业务服务只接收 `ValidatedOutput`。严格契约不支持时 fail-closed；`json_object` 仅在契约显式允许时使用。
- **理由**：当前 `json_object + 手动 parse` 将 Provider、角色和业务领域规则混在一起，无法稳定覆盖课纲、画像、教学决策及未来工具参数等多种输出。独立层可统一版本、schema hash、错误语义、Fake/Recorded/Live 行为和安全边界。
- **代价**：需要维护契约 Registry、Provider 能力矩阵和 schema 快照；Provider 不支持严格格式时部分场景会直接失败，不能依赖静默降级维持表面成功率。
- **拒绝方案**：继续让业务传入 `parse_*`、在 Adapter 中按角色改写字段，或所有场景固定使用 `json_object`；这些方案会造成契约漂移、不可审计的隐式修复和跨场景复用困难。

## 8. 开发任务卡

| 任务 | 负责角色 | 依赖 | 输入/输出 | 验收 |
| --- | --- | --- | --- | --- |
| T1 API 映射与 OpenAPI/前端客户端 | 玄武+织梦 | ADR-01、旧路由清单 | 旧契约→新 DTO/客户端 | AC-10 全量回归与 v1 负向 |
| T2 Classroom Runtime/审批 | 玄武+灵枢 | ADR-02/03 | Run、Action、Approval、Sandbox Port | AC-01～07、09；故障注入 |
| T3 Practice 模块与快照执行 | 玄武+镇岳 | T2、沙箱安全条件 | snapshot/执行/结果 Port | 固定 hash、资源上限、未知结果对账 |
| T4 Learning/Identity/Project/Data Rights 模块化 | 玄武 | ADR-01/02 | 公开服务与 UoW | 业务回归、属主/冻结/删除 |
| T5 前端 feature 与单一 Session Store | 织梦+流光 | T1/T2 | 新 REST/SSE、审批 UI | 断线恢复、无 fallback、可访问状态 |
| T6 依赖门禁、清理 runbook、观测 | 云舟+明镜 | T1～T4 | CI 规则、cutover 脚本、指标、证据目录 | AC-08/10/11，回滚与审计演练 |
| T7 Model Output Contract Layer | 灵枢+玄武+镇岳 | ADR-02、ADR-05 | 契约包、Registry/runtime、Gateway Port、Provider 能力矩阵、契约测试 | strict/json_object/unsupported/truncate/repair 矩阵；typed output 一致性；原始输出不穿透 |

开发准入按 §6.2 的设计复核执行；staging 和发布验证不作为开始编码的前置，也不能由设计稿替代。获批方案仅在上述范围内实施，新增动作、历史迁移或生产公开灰度须重新授权。
