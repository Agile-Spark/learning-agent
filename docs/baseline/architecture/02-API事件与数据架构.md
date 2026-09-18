# API、事件与数据架构

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.3.2 |
| 文档状态 | 联评合入（有条件）/ MVP-5.2 API 增量已回写 |
| 作者 | 穹顶（合入镇岳/灵枢联评；5.2 增量穹顶） |
| 日期 | 2026-09-16（5.2 增量 2026-09-18） |
| 关联文档 | [00](./00-总体架构设计.md)、[01](./01-Agent与学习状态架构.md)、[03](./03-安全隐私与沙箱架构.md)、[合入纪要](../../releases/MVP-5.0/reviews/联评/联评合入纪要-穹顶.md)、[灵枢-T1.2 画像 Chat 规格](../../releases/MVP-5.0/specs/灵枢-T1.2-画像Chat规格.md) |

## 1. 目标

定义前后端边界、权威数据模型、事件溯源约定、关键 REST/SSE 契约、错误码与鉴权约定，使玄武 / 织梦可直接开工，并与明镜契约测试对齐。

## 2. 前后端边界

| 职责 | 前端（Next.js） | 后端（FastAPI） |
| --- | --- | --- |
| 页面渲染与路由 | ✅ | ❌ |
| 浏览器会话 Cookie / OIDC 回调展示 | ✅（BFF 可代理） | ✅（权威校验 Token / Session） |
| 对象级授权 | 仅做 UX 隐藏 | ✅ 每次请求强制校验 |
| 掌握 / 目标 / 项目状态 | 展示投影 | ✅ 权威写入 |
| SSE 消费与重连 | ✅ | ✅ 发布已持久化事件 |
| 模型 / 沙箱密钥 | ❌ | ✅ 仅服务端持有 |
| 运行时响应校验（Zod） | ✅ | ✅（Pydantic）双端校验 |

约定：

- 浏览器只调用同源 `/api/backend/*` 或经 Next rewrite 的 `/api/v1/*`；
- 所有变更类请求携带 `Idempotency-Key`（UUID）；
- 所有响应带 `request_id`；SSE 事件带单调递增 `event_id`（字符串，可作 `Last-Event-ID`）。

## 3. 鉴权约定（有条件接受 — 镇岳 R-S2/R-S3）

### 3.1 会话基线（实现必须遵守；IdP 品牌待确认）

| 决策项 | 基线（有条件接受） | 最终选型 | 确认人 |
| --- | --- | --- | --- |
| 协议 | **OIDC Authorization Code + PKCE** | IdP 品牌待确认 | 镇岳 + 北辰 |
| 浏览器凭证 | 优先 **BFF Session Cookie**：`HttpOnly; Secure; SameSite=Lax`；或等价短期 Token | **待确认**载体细节 | 镇岳 |
| Access 寿命 | 建议 ≤1h；Refresh **旋转** + 服务端吊销列表/会话版本号 | **待确认**数值 | 镇岳 |
| CSRF | Cookie 会话的**所有状态变更 API** 必须 CSRF（Double Submit 或 Synchronizer Token）；**SameSite 不单独够用** | 随载体 | 镇岳 + 玄武 |
| 登出 | 吊销服务端会话；已签发 refresh 失效 | 实现强制 | 玄武 |
| SSE | 与 REST **同一鉴权主体**；**禁止**「仅 query 长期 token」订阅 | 实现强制 | 玄武 + 镇岳 |
| 登录失败 | IdP + 应用层按路由限流；429 | 实现强制 | 玄武 |
| MFA | **待确认**是否强制 | — | 北辰 / 法务 |

开发期可用 mock IdP；**未完成上表签字不得对接生产 IdP**。

### 3.2 授权模型

- 资源均带 `owner_user_id`；MVP 单用户工作区，`workspace_id = owner_user_id`（预留字段）；
- 服务端每个 handler 执行：认证 → 资源加载 → `owner_user_id == subject` → 状态机允许 → 业务；
- **跨用户不可见资源**：统一返回 **`404 NOT_FOUND`**（不泄露存在性）；
- SSE 订阅与 REST **同等鉴权**；断线重连后重新校验 subject；`thread_id` / `snapshot_id` / 导出 object key 全部纳入越权用例；
- 禁止仅依赖前端隐藏按钮；禁止 Agent 自行声称用户身份。

### 3.2.1 向量 / RAG ACL（反对「先检索后过滤」）

- 情景记忆 / 用户向量检索的 SQL 或过滤表达式**必须**在检索谓词中带 `owner_user_id = :subject`（或等价 ACL）；
- **禁止**以「先全局/宽表检索、再在应用层过滤」作为**唯一**访问控制；
- 课程公开库与情景记忆分索引；跨域召回为零泄漏验收项（明镜 + 镇岳）。

### 3.2.2 RLS 门禁（公开灰度前）

- MVP **接受**应用层 `ensure_owner` 为第一道；
- **有条件要求**：公开灰度前对含 `owner_user_id` 的用户数据表启用 PostgreSQL RLS（`SET LOCAL app.user_id`）；课程公开元数据表单独策略；
- 未启用 RLS 不得进入公开灰度（书面例外见 03）。

### 3.3 幂等与并发

- 写接口：`Idempotency-Key` + 请求哈希存入 `idempotency_record`，24h 内相同键返回首次结果；
- 掌握 / 画像等投影更新使用 `expected_version` 乐观锁；冲突返回 `409 VERSION_CONFLICT`；
- 同一 `thread_id` 同时仅允许一个 in-flight run（租约）；冲突返回明确错误（建议 `409 RUN_IN_FLIGHT`）。

## 4. 错误码约定

统一错误体：

```json
{
  "error": {
    "code": "GOAL_NOT_CONFIRMED",
    "message": "目标计划尚未确认，无法进入课堂",
    "request_id": "req_...",
    "details": {}
  }
}
```

| HTTP | code 示例 | 含义 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 请求体 / 查询参数不合法 |
| 401 | `UNAUTHENTICATED` | 未登录或 Token 失效 |
| 403 | `FORBIDDEN` | 已认证但无资源权限 |
| 404 | `NOT_FOUND` | 资源不存在，**或**对当前用户不可见（授权语义，见 §3.2） |
| 409 | `VERSION_CONFLICT` / `IDEMPOTENCY_CONFLICT` | 版本或幂等冲突 |
| 422 | `STATE_TRANSITION_DENIED` / `ROLE_REQUIRED` / `NO_STRUCTURED_DRAFT` | 状态机不允许该操作；画像未选角色时 Chat/regenerate；**画像 confirm 无可用结构（MVP-5.2）** |
| 429 | `RATE_LIMITED` | 限流 |
| 502 | `UPSTREAM_MODEL_ERROR` | 模型供应商失败（可重试类另标） |
| 503 | `SANDBOX_UNAVAILABLE` | 沙箱不可用 |
| 504 | `UPSTREAM_TIMEOUT` | 上游超时 |

业务码补充：`GOAL_NOT_CONFIRMED`、`COURSE_VERSION_FROZEN`、`MASTERY_LOW_CONFIDENCE`、`QUOTA_EXCEEDED`、`DELETION_IN_PROGRESS`、`ROLE_REQUIRED`（画像 Chat 前置；HTTP 422）、`NO_STRUCTURED_DRAFT`（画像 confirm 无结构；HTTP 422；MVP-5.2）。

## 5. 数据模型（权威实体）

### 5.1 ER 概览

```mermaid
erDiagram
    USER ||--o| LEARNER_PROFILE : has
    USER ||--o{ LEARNING_GOAL : owns
    LEARNING_GOAL ||--o| CLASSROOM_THREAD : has
    LEARNING_GOAL }o--|| COURSE_VERSION : locked_to
    COURSE_VERSION ||--o{ SKILL_NODE : contains
    SKILL_NODE ||--o| SOCRATIC_SCRIPT : binds
    USER ||--o{ NODE_MASTERY : projects
    USER ||--o{ MASTERY_EVIDENCE : appends
    CLASSROOM_THREAD ||--o{ LEARNING_EVENT : streams
    USER ||--o{ PRACTICE_SESSION : owns
    PRACTICE_SESSION ||--o{ SANDBOX_RUN : runs
    LEARNING_GOAL ||--o{ PROJECT_STAGE : stages
    USER ||--o{ REVIEW_ITEM : queues
    USER ||--o{ BADGE_AWARD : earns
```

### 5.2 核心表（逻辑）

| 实体 | 关键字段 | 说明 |
| --- | --- | --- |
| `user_account` | `id`, `external_subject`, `status` | 与 IdP 映射 |
| `learner_profile` | `user_id`, `role`, `tech_basics`, `preferences`, `socratic_dial_base`, `profile_version`, `profile_json` | 跨目标共享；角色必填后才允许画像 Chat |
| `learning_goal` | `id`, `owner_user_id`, `raw_text`, `parsed_fields`, `status`, `course_version_id`, `plan_json` | 状态见下 |
| `course` / `course_version` | `id`, `slug`, `semver`, `status`, `published_at` | 仅 `published` 可被锁定 |
| `skill_node` | `id`, `course_version_id`, `title`, `difficulty`, `prereqs[]`, `bloom_target`, `script_id` | DAG 存邻接，不用图库 |
| `socratic_script` | `id`, `levels_json`, `misconceptions[]` | L0–L4 |
| `classroom_thread` | `id`, `goal_id`, `phase`, `current_node_id`, `checkpoint_ref` | 仅 confirmed goal 可创建 |
| `learning_event` | `id`, `thread_id`, `seq`, `type`, `payload`, `created_at` | 不可变追加 |
| `node_mastery` | `user_id`, `node_id`, `dimensions`, `score`, `algorithm_version`, `version` | 投影 |
| `mastery_evidence` | `id`, `user_id`, `node_id`, `layer`, `refs`, `weight` | 可重放 |
| `practice_session` | `id`, `user_id`, `goal_id`, `node_id`, `title` | 练习记录列表来源 |
| `code_snapshot` | `id`, `object_key`, `checksum`, `language` | 不可变 |
| `sandbox_run` | `id`, `practice_id`, `status`, `result_json`, `quota_units` | 与 Job 关联 |
| `project_stage` | `id`, `goal_id`, `rubric_ref`, `status`, `artifact_refs` | 阶段验收 |
| `review_item` | `id`, `user_id`, `node_id`, `due_at`, `interval_days` | P0 持久化；提醒为 P1 |
| `badge_award` | `id`, `user_id`, `badge_code`, `earned_at` | 由事件投影 |
| `points_ledger` | `user_id`, `earned`, `remaining` | MVP 只展示，不实现支付 |
| `outbox_event` / `job` | 标准 Outbox + 租约字段 | Worker 消费 |
| `deletion_request` | `id`, `user_id`, `status`, `proof` | 数据权利 |
| `idempotency_record` | `key`, `request_hash`, `response_ref` | 幂等 |

索引建议：`(owner_user_id, updated_at)`、`(thread_id, seq)`、`(user_id, node_id)` 唯一掌握投影、`(due_at)` 复习扫描。

### 5.3 目标状态机

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> clarifying
    clarifying --> draft
    draft --> diagnosing
    clarifying --> diagnosing
    diagnosing --> plan_ready
    plan_ready --> awaiting_confirmation
    awaiting_confirmation --> plan_ready: 用户要求修改
    awaiting_confirmation --> active: 显式确认
    active --> paused
    paused --> active
    active --> completed
    active --> archived
```

约束：`active` 前不得创建 `classroom_thread` 正式进度；确认时事务锁定 `course_version_id`。

### 5.4 课堂线程 phase

与 [01](./01-Agent与学习状态架构.md) 一致：`INTAKE`…`COMPLETED` / `PAUSED`。API 只接受白名单 transition。

### 5.5 沙箱 run 状态

`queued → running → succeeded | failed | timed_out | unknown → destroyed`

`unknown` 必须先按 execution token 查询，禁止盲目重跑。

## 6. REST 资源（P0 关键）

Base path：`/api/v1`。下列均为 **proposed**。

### 6.1 健康

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health/live` | 进程存活；响应 `{ "status": "ok" }` |
| GET | `/health/ready` | DB / Redis / 关键依赖就绪（灰度前必须） |

### 6.2 画像与个人中心

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/me` | 用户基础信息 |
| GET | `/me/profile` | 画像摘要（可含 `pending_draft` CTA 投影；MVP-5.2） |
| PUT | `/me/profile/role` | 设置角色（预置或自定义） |
| POST | `/me/profile/chat/turns` | 画像 Chat 一轮（需已选角色；契约见 [灵枢-T1.2](../../releases/MVP-5.0/specs/灵枢-T1.2-画像Chat规格.md)；MVP-5.2 可回显 `suggested_profile_updates` / `pending_draft`） |
| POST | `/me/profile/confirm` | **MVP-5.2**：确认保存整份画像（合并 `pending_profile_draft` → 权威；升 `profile_version`；无结构 → `422 NO_STRUCTURED_DRAFT`）。确认前**保留**启发式/静默写（产品 A1） |
| POST | `/me/profile/regenerate` | 重新生成画像（异步 Job 可；无角色 → `ROLE_REQUIRED`） |
| GET | `/me/badges` | 徽章列表 |
| GET | `/me/points` | 积分只读展示 |
| GET | `/me/practices` | 练习记录分页 |

积分充值、完整设置后台：**MVP 不实现**，前端展示入口即可。

### 6.3 目标 / 诊断 / 计划

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/goals` | 创建目标草稿（Idempotency-Key） |
| GET | `/goals` | 列表 |
| GET | `/goals/{goal_id}` | 详情（MVP-5.2：存在课堂线程时可含 `learning_progress`；无线程 → `null`） |
| POST | `/goals/{goal_id}/clarify` | 提交澄清回答 |
| POST | `/goals/{goal_id}/diagnostic/answers` | 提交诊断答案 |
| GET | `/goals/{goal_id}/plan` | 计划预览 |
| POST | `/goals/{goal_id}/plan/confirm` | 显式确认 → `active` |

### 6.4 课堂

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/goals/{goal_id}/classroom/thread` | 确认后创建或获取线程 |
| GET | `/classroom/threads/{thread_id}` | 快照（phase、节点；**MVP-5.2** 可含 `learning_progress`） |
| GET | `/classroom/threads/{thread_id}/history` | **MVP-5.2**：消息 hydrate（`user_message` / `assistant_message`）；重进课堂用；H3-a 验收绑定 PG 权威路径 |
| POST | `/classroom/threads/{thread_id}/turns` | 提交用户回合（文字；语音待确认）；**MVP-5.2** 响应可含 `context_meta`（B2=`context_used`，B3=`reference_preview[]`）与 DEV-only `debug_context` |
| POST | `/classroom/threads/{thread_id}/actions/help` | 显式求助 → Dial 归零路径 |
| GET | `/classroom/threads/{thread_id}/events` | SSE 订阅 |

**MVP-5.2 读模型要点（极短）**：

- `learning_progress`：共享 DTO；算法 `path_index_v1`（路径索引代理完成数；**禁止**读掌握投影）；挂载于 thread 与 goal。
- 历史权威：`learning_event` 追加；hydrate 后再用 SSE `Last-Event-ID` 追增量。
- 字段名以 OpenAPI 为准（见 [MVP-5.2 specs/01](../../releases/MVP-5.2/specs/01-API契约与数据模型增量.md) 与 [ERRATA E-01](../../releases/MVP-5.2/ERRATA.md)）。

### 6.5 练习 / Playground

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/practices` | 创建练习会话（关联 goal/node） |
| GET | `/practices/{practice_id}` | 详情 |
| PUT | `/practices/{practice_id}/code` | 保存代码（可产生 snapshot） |
| POST | `/practices/{practice_id}/runs` | 提交运行 → `202` + `run_id` |
| GET | `/practices/{practice_id}/runs/{run_id}` | 运行结果 |

### 6.6 项目与掌握

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/goals/{goal_id}/project` | 阶段与进度 |
| POST | `/goals/{goal_id}/project/stages/{stage_id}/submit` | 提交阶段验收 |
| GET | `/me/mastery` | 能力地图投影 |
| GET | `/me/review-queue` | 复习队列（提醒 P1） |

### 6.7 数据权利

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/me/export` | 导出请求 → `202` |
| GET | `/me/data-requests/{id}/download` | **鉴权下载**；短 TTL 签名 URL（建议 ≤15m，**待确认**）；完成后可用户触发作废 |
| POST | `/me/deletion` | 删除请求（二次确认字段）；处理中冻结写入 `DELETION_IN_PROGRESS` |
| GET | `/me/data-requests/{id}` | 查询进度 |

导出包 object key 纳入越权用例；签名 URL 不得嵌入长期会话 token。

## 7. SSE 事件契约

端点：`GET /classroom/threads/{thread_id}/events?Last-Event-ID=`

事件类型（`event:` 字段）：

| type | 含义 | 是否可丢 |
| --- | --- | --- |
| `snapshot_hint` | 建议客户端拉 REST 快照 | 可 |
| `token_delta` | 流式 Token | 可丢，最终以 `assistant_message` 为准 |
| `assistant_message` | 完整助手消息（已持久化） | 不可丢 |
| `phase_changed` | 线程 phase 变更 | 不可丢 |
| `mastery_updated` | 掌握投影变更摘要 | 不可丢 |
| `sandbox_run_updated` | 练习运行状态 | 不可丢 |
| `error` | 可恢复错误 | 不可丢 |

载荷最小字段：`event_id`, `thread_id`, `occurred_at`, `type`, `data`。

约束：

- Token 增量可丢失；最终状态必须可用 REST 快照重建；
- **不可丢事件仅在对应业务事务提交后发布**（经 Outbox 或等价）；禁止未提交即推送；
- SSE 与 REST 同一鉴权主体；禁止仅靠 query 长期 token；
- 代理超时、心跳间隔、最大连接数由云舟验证（见 04）。

### 7.1 练习 → 掌握事件契约（灵枢 S1）

| 源 | 内部/Outbox 事件 | 条件 | 掌握影响 |
| --- | --- | --- | --- |
| `sandbox_run` succeeded + 规则通过 | `practice.sandbox_result_recorded` | 幂等键=`practice_run_id` | 可写 `can_do` 证据候选；可关联 `goal_id`/`thread_id`（若有） |
| 课堂采纳或 Policy 提升 | `practice.evidence_promoted` | 显式或自动（自动待产品确认） | 进入证据池；**不**单独 `mastered` |
| 失败/超时 | `practice.failed_no_mastery` | — | 可写误解候选；不授掌握 |

`sandbox_run_updated` SSE 在 run 行提交后发布；若同时写证据，与掌握投影同事务或严格顺序：先证据事件 → 再投影 → 再 SSE。

## 8. 领域事件（Outbox）

内部事件名建议：

- `goal.confirmed`
- `learning_event.appended`
- `mastery.projection_updated`
- `sandbox_run.finished`
- `practice.sandbox_result_recorded`
- `practice.evidence_promoted`
- `practice.failed_no_mastery`
- `project_stage.completed`
- `badge.awarded`
- `deletion.completed`

Outbox 与业务同事务写入；Worker 至少一次投递，消费者幂等。**面向用户的不可丢 SSE 载荷必须源自已提交 Outbox/事件行。**练习场→课堂证据语义见 [01 §7A.5](./01-Agent与学习状态架构.md)。

## 9. 迁移策略

- 使用 Alembic（或等价）版本化迁移；每迁移说明升级 / 回滚 / 兼容窗口；
- 破坏性变更：先扩展列 → 双写 / 回填 → 切读 → 删旧列；
- `learning_event`、`mastery_evidence` 只追加，禁止原地改写历史；
- 课程版本撤回：阻止新 goal 锁定；存量 goal 进入显式迁移或冻结流程（产品规则待确认）。

## 10. C4 数据视图说明

- **容器**：Web、API、Worker、PostgreSQL、Redis、对象存储；
- **组件（API 内）**：各应用模块只通过仓储接口访问本域表；跨域经应用服务或事件；
- **代码**：Pydantic schema 与 OpenAPI 同源生成；前端 Zod 与 OpenAPI 对齐（生成或手写契约测试）。

## 11. 待确认问题

1. IdP 品牌与 Cookie 域名；Access/Refresh 精确寿命（基线见 §3.1）；
2. 语音回合是否进入 P0 API（**推荐默认：否**）；
3. 积分是否纯展示还是预留账本扣减接口；
4. 课程版本撤回后存量目标的产品策略；
5. 导出包格式、删除 SLA、签名 URL TTL、法务保留例外；
6. OpenAPI 是否作为前后端唯一契约源（建议是）；
7. 练习证据是否自动提升为课堂证据（建议能做自动、解释/迁移否）。

## 12. 变更记录

| 版本 | 日期 | 变更 | 状态 |
| --- | --- | --- | --- |
| 0.1 | 2026-09-16 | 初稿：实体、状态机、REST/SSE、错误码、迁移 | 建议（待评审） |
| 0.2 | 2026-09-16 | 联评回写：会话决策表、404 授权语义、练习场事件、RAG owner | 有条件接受 |
| 0.3 | 2026-09-16 | 合入镇岳/灵枢：OIDC+PKCE+BFF/CSRF/吊销/SSE 同主体；向量 ACL 禁止先检索后过滤；RLS 灰度门禁；事务后发 SSE；导出鉴权下载 | 联评合入（有条件） |
| 0.3.1 | 2026-09-16 | 指针：`ROLE_REQUIRED` + §6.2 指向 [灵枢-T1.2](../../releases/MVP-5.0/specs/灵枢-T1.2-画像Chat规格.md) | 联评合入（有条件） |
| 0.3.2 | 2026-09-18 | **MVP-5.2**：§6.2 `POST /me/profile/confirm`；§6.4 `GET .../history` + turns `context_meta`；goal/thread `learning_progress`；错误码 `NO_STRUCTURED_DRAFT` | baseline 增量（本地狗粮；**非**生产就绪） |
