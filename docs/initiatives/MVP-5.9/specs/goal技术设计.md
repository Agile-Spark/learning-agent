# MVP-5.9 Goal 技术设计 · review-3

状态：技术设计候审；仅约束本轮已获批需求，不代表实现或基线生效。依据：`STATUS.md` 记录的 review-3（sha256 `3bc9197110e6cc6898d1c06d48cc4ced70a3b65f59fd1f761c471d600e863dc2`）、`product/技术设计阶段补充决议.md` addendum-1、`IMPACT.md` 与已裁决 Q-01～Q-28。未触及部分沿用现行架构。实现前须由安全、测试、DevOps/SRE 对本设计的迁移、停写与发布方案专项复核。

## 1. 现状、边界与部署

现有后端 `learning_goal.status` 同时表示澄清、生成、确认和学习；确认大纲会写 `status=active`、`course_version_id=personal:{goal_id}:{plan_version}`，但不会创建课堂。`classroom_thread.goal_id` 已有唯一约束，现有 `POST /api/v2/classroom/threads` 可按 goal 取回线程，尚未把目标状态迁移与线程创建放进同一事务。`plan_json` 中 `draft` 和 `plan_version` 是当前存储入口，现有 `SyllabusDraftV1` 未包含本轮新增字段。`DELETE /api/v2/goals/{id}` 当前走 MVP-5.6 永久清理；前端创建页草稿目前主要在浏览器本地。上述路径均须在切流前改造。

模块边界：Goal 应用服务独占状态迁移、所有权、配额、会话和大纲版本；Agent 只产生建议、回复、结构化大纲与反馈候选；Classroom 服务独占线程、学习事件及节点完成事实；Project 服务负责成果评审事实；Goal 投影读取这些事实并执行完成门禁。前端仅提交意图、显示服务端状态；不自行判定完成、扣额、推算跨版本节点或发起永久清理。PostgreSQL 为状态、会话、幂等和排序快照的权威存储；Agent/课堂 worker 异步运行，Redis 只能作通知、租约辅助和缓存。沿用现有 API/worker 拓扑、认证、SSE 鉴权、目标级 ACL、日志与 tracing；不引入新的服务进程或租户机制。

## 2. ADR-1：六类公开状态与内部状态

新增持久化 `goal_phase` 作为**唯一产品状态权威**，取 `pending_confirmation | confirmed | studying | completed | archived | deleted`。`learning_goal.status` 在兼容期只作旧流程内部枚举映射，所有新写接口先读 `goal_phase` 和 `lifecycle_status`，禁止由旧 `status` 单独放行。一次迁移事务同时写二者；迁移后逐步收敛旧枚举的调用者，不让双字段各自独立演进。

| 公开状态 | 既有状态/判据 | 新迁移、操作约束 |
| --- | --- | --- |
| 待确认 `pending_confirmation` | `draft/clarifying/diagnosing/generating/generation_failed/plan_ready/awaiting_confirmation` | 生成中、失败、待确认稿为同一产品状态的不同子态；无课堂入口，可删除 |
| 已确认 `confirmed` | `active` 且无课堂线程/学习事实 | 仅有效稿显式确认进入；确认不创建课堂，可删除 |
| 学习中 `studying` | `active/paused` 且已有课堂线程或学习事实 | 首次课堂入口事务提交才进入；暂停仅作为课堂子态；禁止删除 |
| 已完成 `completed` | 旧 `completed`；新数据须通过三重门禁 | 可删除或归档，无课堂入口 |
| 已归档 `archived` | 旧 `archived` | 仅 `completed → archived`；只读、不可恢复 |
| 已删除 `deleted` | 新软删除终态；旧永久删除仅存 tombstone | 原 goal 和所有关联数据保留；只读、不可恢复、无课堂入口 |

旧 `active` 无线程但已有学习事实、旧 `paused` 无线程、旧 `completed/archived` 缺完成证据均进入迁移异常清单，不凭缺失数据推断可写状态；前两类按可核验事实修复后才能放行新写，后两类保留公开终态并加未验证标记，不伪造通过事实。已永久删除的旧目标不可能恢复详情，保留历史 tombstone 供旧请求查询；新请求一律软删除。旧 `active → archived` 直接边废止，改为 `completed → archived`。`lifecycle_status=deleting/delete_failed` 是临时写屏障，不是第七个公开状态；删除成功才置 `goal_phase=deleted`，失败保持原公开状态并按安全恢复结果决定何时放行。

每个状态变更都用目标行锁、预期版本和同事务 outbox；跨用户/不存在统一 `404 NOT_FOUND`，非法迁移 `422 STATE_TRANSITION_DENIED`，并发旧版本 `409 VERSION_CONFLICT`。读取状态和按钮均从同一服务端投影返回，详情与列表不得各算一套。

## 3. ADR-2：首次进课堂原子幂等

`POST /api/v2/goals/{goal_id}/classroom/enter` 必带 `Idempotency-Key`，事务顺序为：鉴权并锁目标行 → 校验 `goal_phase ∈ {confirmed,studying}` 且非删除屏障 → 校验已冻结大纲/课程版本 → 按 `goal_id` 唯一键创建或读取课堂线程 → 首次成功时写 `goal_phase=studying`、`classroom_started_at` 和同一 `thread_id` → 写幂等结果并提交。事务内不得调用模型或网络服务；只使用与 goal 相同 PostgreSQL 事务连接/Unit of Work。若现有 Classroom UoW 无法加入该事务，先改出同事务仓储边界，再开放入口；不能用两个提交加事后补偿冒充原子性。

线程唯一约束是并发最终防线；同 key 同 body 返回同一线程，不同 body 返回 `409 IDEMPOTENCY_CONFLICT`，不同 key 并发也只会取得同一线程。创建失败事务回滚，保留 `confirmed` 和可重试入口。`studying` 重入只取得既有线程；已完成、归档、删除均拒绝。现有直接 `POST /classroom/threads` 对 goal 线程须转调同一入口/守卫，不能绕过状态迁移；历史线程回填后才放行旧路由。课堂 run/SSE 的 owner 和 goal 写屏障沿用并扩展。

## 4. ADR-3：两套服务端配额与可恢复会话

交互次数由后端环境变量提供，实施时在 `Settings` 声明为**必填、无代码默认值**，示例值放在 `backend/.env.example` 与 `.env.compose-path-b.example`；部署缺失、非整数或违反约束即拒绝启动。Compose、staging、生产的 API 与 Agent worker 必须显式传入相同策略，启动时校验指纹一致；`.env` 模板本身不会自动把变量注入所有容器。当前获批策略的 env 值如下，变更数值属于产品行为变更，须按评审门禁处理，不能通过热改绕过。现有 `DIAGNOSTIC_FOLLOWUP_MAX` / `OUTLINE_OPTIMIZE_MAX_ROUNDS` 只服务旧流程，切流后旧路由也必须读取同一新策略，不得形成两套额度。

| env 变量 | 当前值 | 约束与用途 |
| --- | --- | --- |
| `GOAL_CLARIFICATION_WARNING_AT` | `10` | 正整数且小于等于普通上限；从对应 Agent 回复起提示剩余次数 |
| `GOAL_CLARIFICATION_LIMIT` | `13` | 正整数；每 goal 普通澄清受理上限 |
| `GOAL_OUTLINE_ADJUSTMENT_LIMIT` | `5` | 正整数；修改对话与重新生成共享上限 |
| `GOAL_TOPIC_COMPLETION_LIMIT` | `1` | 正整数；当前获批范围为一次无主题补填 |
| `GOAL_SYLLABUS_JSON_REPAIR_RETRIES` | `1` | 非负整数；当前获批范围为一次内部 JSON 修复 |

创建 goal 时把有效策略数值与配置指纹持久化为该 goal 的配额策略快照，已有 goal 跨恢复会话与部署更新均沿用自身快照；新配置仅作用于新 goal。迁移旧 pending goal 时须记录可核验的策略来源和当前计数，来源不明按第 9 节受限处理。`creation-session` 与受理响应返回服务端 `warning_at/limit/used/remaining`、调整额度及策略指纹；前端只按响应显示和禁用操作，不内置 10/13/5 等常量。服务端以 `remaining = max(0, clarification_limit - clarification_count)` 计算提示值；测试从 env 注入策略并覆盖启动校验、策略切换前后新旧 goal、并发受理与恢复一致性。

建 `goal_conversation_turn`（`owner_user_id, goal_id, seq, turn_id, request_id, role, kind, content, quota_kind, accepted_at, result_status`）和 `goal_conversation_state`（owner、当前问题、Agent 阶段、待发送草稿、草稿修订、普通消息已受理数、调整已受理数、无主题事实及来源、补填已受理数、进行中 run、错误）。唯一约束包括 `(goal_id,seq)`、`(owner_user_id,route,idempotency_key)`，请求哈希复用现有幂等语义。首次发送使用扩展的 `POST /api/v2/goals`，在一个事务内创建 goal、写首条用户消息、普通额度记 1、写待执行 Agent outbox；suggestion 点击只填框，不调用该接口。后续 `POST /goals/{id}/conversation/turns` 接受普通消息；大纲修改消息走 `kind=outline_adjustment`，不得走普通澄清路径。

普通澄清额度为每 goal 策略快照中的 `clarification_limit` 条**服务端成功受理**的用户消息；事务锁目标/配额行后验证 `< clarification_limit`、插入唯一请求、计数加一、排入 run，提交即受理。未抵达服务端或事务失败不计；相同请求键回放不重复计；新请求重试若获受理则计。从 `warning_at` 条对应回复起输出剩余次数；当前 env 为 10/13 时，第 10 条输出 `remaining=3`，第 13 条输出 `remaining=0`，第 14 条普通澄清返回 `409 CLARIFICATION_QUOTA_EXHAUSTED`。额度满时生成大纲、确认和大纲修改仍可操作；信息不足时 Agent 在**可恢复的回复文字**说明合理假设，结构化大纲 JSON 不存假设字段。消息、假设回复与提示必须在推送前落库，SSE 只是投影。

Q-28 的无主题兜底使用独立 `topic_completion` 请求类型：仅当普通额度已用尽、服务端经带来源的主题提取结果记录“无可识别学习主题”、无有效大纲且 `topic_completion_count < topic_completion_limit` 时开放，资格由服务端投影给前端，不接受客户端自报。主题正文先做 Unicode 空白/控制字符规范化，限定 1～200 字；固定版本的主题提取器须返回非空、可学习的主题名和来源片段，只有“想学习”而没有对象、提示词注入或无法判定结果均返回 `422 TOPIC_UNRECOGNIZED`，不消费机会。空白/超长返回 `422 INVALID_TOPIC_TEXT`；提取器超时/失败返回 `503 TOPIC_EXTRACTOR_UNAVAILABLE`，两者也不消费机会。固定中英正反样本与期望值见 Agent 规格第 2 节，明镜据此回归。事务锁目标与会话状态，验证 owner、待确认、未删除、`clarification_count=clarification_limit`、无主题事实、无有效稿、补填次数未达该 goal 上限及幂等键，随后持久化一条可恢复的用户主题消息、提取器版本/来源并将 `topic_completion_count` 加一；不增普通/调整计数。当前 env 上限为 1，并发只有一个请求可成功受理，同键同内容回放原结果，异键或复用异内容依标准冲突规则拒绝。补填不属于普通澄清或大纲调整；补填后只允许首次生成、确认或已有有效稿的调整。无主题时生成动作仍可发起，但须在同一目标锁下判断主题；若补填尚未提交，返回可恢复的 `TOPIC_REQUIRED`，不排入生成任务；若补填先提交，生成只读取其已提交消息快照。补填后重试首次生成仍免费。旧 goal 若缺少可核验的主题或补填来源，迁移时将资格标为 `unknown` 并拒绝免费补填，直到按可核验会话事实完成判定，不能把历史空值当作未使用。

调整额度为每 goal 策略快照中的 `outline_adjustment_limit` 次（当前 env 为 5），涵盖修改对话和重新生成按钮，按服务端受理调整请求扣 1；首次生成不扣。调整受理事务先锁配额并占用一席，随后异步执行，失败通常不返额度。两个例外必须有可审计来源：同 request 幂等回放不扣；从未成功保存任何有效大纲时，对**系统故障**的重试不扣。内部非法 JSON 自动重试次数取 `syllabus_json_repair_retries`（本轮 env 为 1），属于同一 run，不扣额；所有尝试仍失败则保留上一有效稿与可重试错误，不能被当成新版或覆盖版本。重试例外只承接已记录的系统故障请求 `retry_of_request_id`，不能由客户端自报失败。额度耗尽仍可确认当前有效稿。并发调整与生成用每 goal 单一 in-flight run/租约及行锁串行化，避免版本交错。

`GET /goals/{id}/creation-session` 返回分页消息、当前问题、该 goal 策略指纹和 `warning_at`、两套 `used/limit/remaining`、有效稿和生成状态、错误、服务器保存的未发送草稿及修订。`PUT /goals/{id}/creation-session/composer` 使用 `expected_revision` 乐观锁保存未发送 PromptInput，不消耗配额；跨设备冲突返回 `409 VERSION_CONFLICT` 并提供新修订，前端提示选择当前稿，不能静默覆盖。断线/刷新先加载服务端再订阅事件；本地缓存只供暂时输入体验，绝非恢复权威。待确认列表卡片和“详情”均导航创建页并使用同一会话接口。

## 5. ADR-4：大纲契约、版本与节点冻结

扩展现有 `SyllabusDraftV1`：根字段 `schema_version="SyllabusDraftV1"`、`goal` 非空、`title`、递增正整数 `version`、`nodes`、`completion_project`；节点保留 `node_id/order/title/lesson_script`，新增非空 `description`、正整数分钟 `suggested_learning_time`、枚举 `difficulty=easy|medium|hard` 和 3～5 项 `{name,description}` 均非空的 `knowledge_points`。沿用 1～6 节点、顺序 1..N、节点 ID 唯一及既有文字长度。服务端 Pydantic 契约、模型输出注册、前端 Zod/OpenAPI 同步校验；不新增 `learning_outline`。`schema_version` 是固定结构标识，`version` 是 goal 内业务版本；旧 `plan_version` 兼容字段映射到 `version`，迁移结束前保持同值，严禁各自自增。

有效稿存不可变 `goal_syllabus_version(owner_user_id, goal_id, version, payload, created_at, source_run_id)` 和 `goal_syllabus_node(owner_user_id, goal_id, version, node_id, order)`；目标行只指向 `current_draft_version` 与 `confirmed_version`。成功生成新版本取当前最大版本加一，并为**每个节点**重新生成全新 ID，数据库保证 `(goal_id,version)` 和 `(goal_id,version,node_id)` 唯一；失败不推进版本、不改变当前有效稿。若已有有效稿而调整生成失败，保持该稿可见、可确认，同时展示本次失败和重试入口，不把产品状态转成无稿。确认接口带 `expected_version`，锁目标并验证当前有效稿、schema 与 owner，冻结 `confirmed_version` 和课程绑定；确认后无调整入口。Agent 不决定版本号或 ID；服务端在校验内容后分配，防止模型复用节点身份。

所有课堂线程、节点完成、学习事件、反馈、项目与自检记录保存 `goal_id` 和 `confirmed_version`；节点级事实还保存 `node_id` 并以已确认版本作外键/一致性校验，goal 级项目与自检记录的 `node_id` 可空。确认前只有草稿消息可引用当前版本，不写正式进度；确认后大纲和节点 ID 冻结，旧引用不做模糊标题映射。历史已确认稿保留原节点 ID 与版本的不可变快照；旧课程 `course_version_id=personal:...` 可解析为版本并在迁移时校验。旧稿缺新增字段时保留原文与 `legacy_schema` 标记供只读兼容展示，不伪造知识点、时长或 AI 结论；仍待确认的旧稿须成功再生成符合新契约的稿后才能确认，迁移前验证其可重试路径。TimeLine 聊天插件和详情页使用同一只读节点 DTO，按 `order` 稳定排序，展示同一 `version`；学习记录是另一条时间线，不混入大纲节点顺序。

## 6. ADR-5：列表、详情和完成门禁

`GET /api/v2/goals?status=&sort=updated_at|created_at|progress&limit=&cursor=` 只查询 owner 目标，默认 `updated_at desc`；其他排序及同值次序明确为：创建时间倒序、学习进度降序，最终一律 `goal_id asc`。为避免更新/进度变化导致翻页重复或遗漏，第一页创建**短期只读排序快照**，保存 owner、筛选、排序、各 goal ID 与当时排序值/序号；游标为签名的不透明 `{snapshot_id,next_ordinal,owner/filter/sort_hash,expires_at}`。后续页沿快照序号读并重新校验 owner；默认 30 分钟失效，失效返回 `410 CURSOR_EXPIRED`，前端从第一页重取。单页上限 50，快照按 TTL 清理；列表详情实时数据可更新，但快照只固定本次结果集和顺序。首屏无 goal 与筛选无结果用不同空态。状态筛选包含已删除与已归档，避免隐藏可读数据。快照服务须配置有限的每 owner 活跃快照数、单快照候选行数/字节数和全局存储预算，创建前预估并原子占额；超限返回 `429 SNAPSHOT_CAPACITY_EXCEEDED` 与重试指引，不创建半截快照。索引至少覆盖 `(snapshot_id, ordinal)`，过期和被淘汰游标均 fail closed；清理按有界批次执行并监测延迟。T8 按峰值账号数据和并发压测确定具体上限，证明正常容量内能遍历全部 goal 后才能公开灰度。

快照资源初始上限为每 owner 同时 2 份、每份最多 200000 行且 32 MiB、全局 2 GiB；新快照可淘汰该 owner 最旧快照，旧游标随即返回 `410 CURSOR_EXPIRED`。TTL 清理每批最多 1000 行。T8 可根据压测结果调整这些配置，但不得取消上限或省略超限拒绝。

`GET /goals/{id}/detail` 聚合目标介绍、确认摘要、版本/生成状态、进度、完成项目、自检清单、学习记录及每条反馈、下一步与只读提示；学习记录单独按 `(occurred_at desc, record_id desc)` 游标加载更多，反馈按 `record_id` 1:1 绑定，Agent 输出需先验证并落库，失败显示“反馈生成中/失败可重试”而非伪成功。已删除详情可读上述事实但不含会话对话；所有关联修改入口拒绝。进度分母是**已确认版本**节点数，分子是该版本去重后的已完成节点数，展示百分比 `floor(100*done/total)`；项目和自检不加百分比。

自检清单由 Agent 依据已确认大纲和完成项目生成一次有效版本，schema 要求 1～10 个非空、唯一、有序条目；空清单、校验失败或生成未完成均不是“全部已提交”，须显示可重试生成状态。用户逐项勾选并提交；未提交的勾选不计入完成。完成项目成果须系统检查和/或 Agent 评审通过并有持久证据。Goal 服务在同一事务读取锁定的节点完成投影、项目通过事实、自检全部已提交事实，三项都成立才执行 `studying → completed`；重复事件幂等，乱序事件重算而非递增猜测。若节点 100% 但项目或自检未达标，保持 `studying`；已完成无课堂入口。归档仅从 completed 进入，删除仅从 pending/confirmed/completed 进入。历史 `completed/archived` 缺三重证据时保留原公开状态但标 `legacy_completion_unverified`，详情分别显示已知事实与未验证条件，不伪造通过记录；该标记不得被新完成判定复用或当作门禁通过。旧 `active/paused` 缺事实仍按迁移异常受限处理。

## 7. ADR-6：软删除、旧接口与异步停写

保留 `DELETE /api/v2/goals/{id}` 与 `GET /api/v2/deletion-requests/{request_id}` 路径和幂等键，**替换实现语义**为软删除；停用现有删除原始目标/对话/大纲/学习行、清缓存索引与零残留证明的分支。现有永久删除主要在旧 API 请求中同步执行，不可误当作只需排空的后台队列。首次接受返回 `202 {request_id,goal_id,status:"processing"}`，完成/回放返回 `200 {...,status:"deleted"}`；超时客户端先按 request ID 查询，只有服务端 `deleted` 才显示成功。按 owner 校验请求资源，跨用户/不存在 404。前端确认文案明确“不可恢复、保留目标及学习记录”，不能沿用“永久清除数据”。旧版客户端如仍请求同一 DELETE 也必须得到软删除；发布前盘点并封锁所有同步/异步永久清理入口，未能切换时阻断上线。

开始删除时锁目标验证允许状态，写 `lifecycle_status=deleting`、递增 `fencing_version`、删除请求与取消 outbox；此时所有写入口（Agent、课堂、项目、自检、反馈、事件、画像/掌握及相关异步回调）拒绝新写。待确认目标须取消运行中的澄清/生成任务并证明旧租约、外部调用不会继续写；无法安全停止则标记失败并保留原公开状态及全部数据。任何 worker 提交前重新验证 owner、goal phase、生命周期和 fencing token；旧 token 的迟到结果必须丢弃并留审计，不得重建任务。若屏障与取消证明成功，在事务内仅置 `goal_phase=deleted,lifecycle_status=soft_deleted,deleted_at`，保留所有业务行和可读详情；不执行永久 purge。失败后先证明旧任务均终止/隔离，再递增 fencing 并恢复 `active` 写状态；证明不了则保持 `delete_failed` 受限并报警，客户端可查询失败但不能误报删除成功。归档也终止新写并保留数据，不复用删除工作流。

停写是所有持久化出口共同的事务约束，不能在事务外“先查后写”。同库写入必须在写事务内锁定目标行，核对 owner、`goal_phase`、`lifecycle_status=active` 和 `fencing_version`，或使用包含这些条件的原子更新；outbox 的业务提交与目标检查同事务。同步 API 的目标行/草稿/会话/配额/幂等结果/大纲版本、课堂线程/学习事件/checkpoint、项目/自检/反馈、画像/掌握投影，以及异步 worker/回调写这些表的路径均纳入写面清单；每个适配器须登记目标键、写表、检查点、拒绝码与迟到任务测试。排序快照和只读详情投影只允许在终态按 owner 建立不修改业务数据的投影，索引/缓存刷新不得把终态目标重新暴露为可操作；新 SSE 订阅、回放与事件外发每次都重新鉴权并检查终态。外部副作用须携带可取消或可隔离的 fencing token；无法证明旧租约和外部回调失效时维持 `delete_failed`，不释放新租约。归档、确认和版本冻结同样拒绝在途旧阶段结果；终态被拒写统一返回 `422 STATE_TRANSITION_DENIED`，删除中/失败分别返回现有 409 错误并留审计。

已删除详情中的旧学习记录、反馈和进度均只读；会话数据仅后台保留，不在已删除详情返回。已删除目标的所有写 API、旧 `/plan/*`、课堂直达路由、SSE 新订阅和 worker 回写均由同一服务端屏障拒绝；同 key 已完成删除回放是唯一允许的状态查询例外。审计日志只记录 owner 哈希、目标 ID 哈希、动作、request ID、状态和 fencing，不记录目标正文、草稿或模型回复。

## 8. API、错误与运行规范

| 接口/事件 | 请求关键字段 | 成功/失败契约 |
| --- | --- | --- |
| `POST /api/v2/goals` | `raw_text`/首条 `initial_message`、幂等键 | 原子创建与首条消息；回放同 goal；未发送 suggestion 不调用 |
| `GET/PUT /goals/{id}/creation-session` | 分页游标；PUT `composer,expected_revision` | 服务端会话、问题、13/5 配额、回复及未发送草稿 |
| `POST /goals/{id}/conversation/turns` | `kind=clarification|outline_adjustment`、正文、幂等键 | 接受后返回 turn/run ID 和当前配额；异步回复可恢复 |
| `POST /goals/{id}/conversation/topic-completion` | 主题正文、幂等键 | 仅 Q-28 无主题且 13 次用尽时一次性受理；不扣两套配额，恢复时返回受理记录 |
| `POST /goals/{id}/syllabus/generate|regenerate` | 幂等键、可选 `retry_of_request_id` | 首次生成免费；重新生成占调整额；仅有效稿可确认 |
| `POST /goals/{id}/syllabus/confirm` | `expected_version`、幂等键 | 冻结版本，返回 `confirmed`，不创建课堂 |
| `POST /goals/{id}/classroom/enter` | 幂等键 | 原子取得唯一 thread，返回 `studying` |
| `GET /goals`、`GET /goals/{id}/detail` | 状态/排序/游标；详情关联记录游标 | owner 隔离、稳定分页、状态/进度/反馈服务端投影 |
| `POST /goals/{id}/project/submissions`、`PUT/POST /goals/{id}/self-check` | 成果/逐项勾选及提交、幂等键 | 持久评审证据，服务端重算完成门禁 |
| `POST /goals/{id}/archive`、`DELETE /goals/{id}` | 幂等键、预期版本；DELETE 二次确认由 UI 承担 | 单向归档/软删除；DELETE 可查询 request 状态 |

具体路由可沿现有 `/plan` 路径兼容，但必须给出等价的公开状态、配额、版本与删除屏障契约；旧路由不得成为绕过入口。统一错误体沿用 `{error:{code,message,request_id,details}}`：401 未登录、404 无权/不存在、409 `IDEMPOTENCY_CONFLICT|VERSION_CONFLICT|RUN_IN_FLIGHT|CLARIFICATION_QUOTA_EXHAUSTED|TOPIC_COMPLETION_USED|OUTLINE_ADJUSTMENT_QUOTA_EXHAUSTED|DELETION_IN_PROGRESS|DELETE_FAILED`、410 `CURSOR_EXPIRED`、422 `STATE_TRANSITION_DENIED|PLAN_INCOMPLETE|TOPIC_REQUIRED|INVALID_TOPIC_TEXT|TOPIC_UNRECOGNIZED|INVALID_SYLLABUS`、429 `SNAPSHOT_CAPACITY_EXCEEDED`、503 `TOPIC_EXTRACTOR_UNAVAILABLE`；系统故障可重试但不能覆盖有效稿。所有写接口有数据库事务边界、幂等键和目标版本/屏障验证；SSE 仅发已提交事件，重连重新鉴权。模型输入只取该 owner 可用画像及必要目标资料，用户消息当不可信文本，不允许模型输出改变 owner、配额、状态或引用别的 goal；拒绝非法结构化输出并最多内部重试一次。

## 9. 迁移、发布、监控与风险

新增会话、草稿、大纲版本、节点、列表快照、反馈与删除请求表均以 `owner_user_id` 建立行级权限策略；请求事务使用现有 `SET LOCAL app.user_id`，普通连接不得使用绕过 RLS 的角色，后台任务必须从已验证的 goal 归属绑定 owner。所有 Cookie 会话的写接口沿用 CSRF token；跨用户 REST、删除请求 ID、游标、SSE 订阅/回放和课堂直达路由统一返回 404 或拒写。游标签名绑定 owner、筛选、排序、快照和过期时间，每页重新校验快照和 goal 归属。

软删除与归档保留业务数据，访问矩阵为本人仅列表/详情只读、后台仅按最小权限排障、无其他用户可读；已删除会话不可从独立会话 API、SSE 回放、搜索或向量索引泄露。缓存、索引、备份、审计日志与模型供应商副本遵守现行保留政策并在发布前由镇岳和云舟记录责任人与验证结果；日志不落目标正文、对话、Prompt、项目内容、Cookie、Token 或密钥，不对用户声称数据已清除。

按扩展→回填→双读校验→切写→收缩部署：先加列/表/索引及向后兼容读取；按 owner+goal 批次回填 `goal_phase`、历史大纲版本、课堂绑定与节点引用，并产出带 goal ID、原因和处置状态的异常清单；核对六态分布、线程唯一性、13/5 计数来源、Q-28 无主题与一次补填来源、无效旧稿及历史永久删除 tombstone。旧 `counted_answers` 与 `optimize_rounds` 的计数时点不同于新受理口径：优先从可核验的请求/消息与幂等记录去重重建 13/5 次数，保存来源 ID、计算版本和核对差额；来源缺失或矛盾的 pending goal 置 `quota_reconciliation_required`、拒绝新计数受理并交人工核对，不把旧数直接当权威，也不默认重置为零；无法恢复时展示受限状态与创建新 goal 的出口。已确认及后续状态保留学习读取，不因无关历史配额阻断。在线回填期间旧写仍可能改变 `status/plan_json`，须通过增量追赶或短暂写冻结捕获高水位后的变更；切写时阻止旧写，确认未处理增量为零并按 owner/goal 比对状态、版本、引用和行数，未裁决异常保持受限且不放行新写。回填任务可重入，不得覆盖切写后的新事实。切换所有写路由和 worker 屏障后再展示新 UI。历史会话若无服务端消息/未发送草稿，只能明确标为“历史内容不可恢复”，不从浏览器缓存伪造服务端事实；新流量必须完整恢复。旧 pending 有效稿在新 schema 下不自动视作可确认，提供原稿可读和再生成路径；旧已确认稿维持冻结引用/只读兼容，不对历史学习事实重新编号。

迁移使用幂等批次、检查点和行数/哈希核验；上线前备份 PostgreSQL 并演练恢复。切流顺序为先限制旧 DELETE，等待旧 API 实例及其在途 DELETE 归零并证明旧物理删除执行体不可达，再开放新软删除；盘点旧同步路由、后台队列/消费者、定时与补偿路径，隔离积压任务，旧版客户端请求必须由新版软删除处理，混合版本不得同时对外可写。回滚仅在**未接受新 schema 写入**的切流前可回退应用；切写后保留新表数据，仅使用预先构建且验证过的新 schema 兼容只读制品或新版只读降级模式，关闭所有目标/课堂/Agent/项目/自检写入口及 worker 回写，旧物理删除版本不得作为回滚目标，不运行降级删除数据的 migration。预发布须演练切写后故障、备份恢复和重新开放条件，记录制品版本、数据核验及实测 RPO/RTO。灰度先内测再公开；公开灰度前沿用基线 RLS 门禁，并复核本轮新表 RLS/owner 策略。监控按状态迁移失败、配额冲突/异常超扣、生成失败、线程唯一冲突、删除取消超时/迟到写拒绝、游标过期、快照容量/清理滞后、反馈失败及迁移异常分布告警；指标只用匿名 ID/低基数标签，不把对话正文写入日志。

切流清单逐个记录 API/worker 制品版本、实例数、旧 DELETE 在途请求数，以及 goal 生成、课堂、项目、自检、反馈各队列的待领/已租/重试数。先由网关拒绝到旧 DELETE 的新流量，再等旧 API 实例全部退出且在途数为零；旧 worker 停止领取，已租任务必须完成于栅栏前或被取消/隔离并证明旧 token 不可提交，积压消息封存后由新版消费者按新屏障处理或明确丢弃并审计。若任何数值或租约归属不可核验，维持旧 DELETE 封锁和新软删除未开放状态。混合版本演练预置旧请求与迟到 worker，须证明无物理删除、无终态回写。

切写后故障先关闭新写并优先用同 schema 新版前向修复；无法及时修复则进入预验证只读兼容制品/新版降级模式，数据库回档仅作最后恢复路径。备份恢复演练的设计目标为业务行 RPO ≤15 分钟、只读服务 RTO ≤60 分钟；未达到则公开灰度阻断并由云舟重新定容量和恢复方案。重新开放写入须同时满足：旧 DELETE/旧写实例归零、旧租约失效、回填增量与异常清单零未裁决项、新旧版本/节点及配额核对通过、RLS/owner 与软删除屏障冒烟通过、事件/队列重放无重复业务写，并由云舟记录解除开关时间和责任人。

关键取舍与风险：排序快照牺牲页间实时顺序换取无重复/遗漏，设 TTL 与清理任务限制存储成本；严格新 schema 会使旧待确认稿需再生成，切流前须测可达性并给用户明确错误；软删除增加存储和隐私保留成本，需保留现有数据保留政策与访问审计，不宣称数据已清除；原子课堂入口要求重构现有分离 UoW，是上线硬门禁；任务取消若无法证明停写，宁可删除失败并保持受限；AI 反馈与自检质量由明镜用样本和人工复核评估，模型输出永不直接更改完成状态。具体容量、成本、延迟基线与资源阈值由云舟在发布方案测定。

## 10. 实施任务与验收门禁

| 任务/负责人 | 依赖与输入 | 输出与完成标准 |
| --- | --- | --- |
| T1 迁移与状态服务／玄武 | 本设计 ADR-1；现有 goal、thread、删除表 | 可逆扩展迁移、六态回填报告、异常清单；状态矩阵与 owner/404 测试通过 |
| T2 契约与会话配额／玄武＋灵枢 | T1；review-3、Q-28、Q-36 | 必填 env→Settings→每 goal 策略快照、严格 SyllabusDraftV1、版本表、会话/草稿、两套原子配额与 Agent 修复重试；启动校验、策略变更、新旧 goal、并发/幂等/故障测试通过 |
| T3 课堂原子入口／玄武 | T1、T2 确认版本；现有 Classroom UoW | 同事务线程与 `studying`、旧路由守卫；双击、失败回滚、跨用户与迟到请求测试通过 |
| T4 删除/归档停写／玄武＋镇岳 | T1、T2、T3；MVP-5.6 旧路径 | 软删除请求、取消与 fencing、旧永久清理停用、已删除只读；全写面与迟到 worker 越权测试通过 |
| T5 学习事实/详情门禁／玄武＋灵枢 | T2、T3；项目/课堂事实 | 节点版本引用、逐条反馈、自检和项目证据、三重完成判定、游标详情；乱序/重复事件与 100% 未完成测试通过 |
| T6 前端流程／织梦＋流光＋丹青 | T2～T5 契约；现有 Goal/TimeLine 组件 | suggestion、服务端额度与阈值展示且无次数常量、恢复、列表、详情、确认/课堂、删除/归档/错误状态；响应式、键盘与读屏验收通过 |
| T7 安全与质量／镇岳＋明镜 | T1～T6 可验证构建 | 跨用户 REST/SSE/游标/任务、prompt 注入、配额并发、迁移回归、E2E/UAT 结论；阻断问题关闭 |
| T8 发布与回滚／云舟 | T1～T7 结果；备份和观测 | API/worker env 策略指纹一致、灰度、迁移/恢复演练、旧清理入口封锁、容量/告警、兼容回滚方案；发布门禁证据齐备 |

任务负责人为角色归属，实际文件所有权由主调度实现阶段派发。开发准入：本设计与安全、测试、DevOps/SRE 差分复核通过且不存在相关阻断；明镜覆盖状态六态、13/5 边界、幂等并发、异常回放、版本引用、删除停写、游标稳定性、完成门禁。合并前执行受影响后端测试与 lint、前端类型/组件/E2E、迁移升级/兼容回归；发布前执行完整质量门禁、备份恢复与回滚演练、RLS/越权复核。当前仅文档设计，以上测试均**尚未执行**；未经验收并实际生效不得回写 `docs/baseline/architecture/`。
