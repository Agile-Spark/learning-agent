# LearningAgent Backend

FastAPI 模块化单体（API + Worker 共用代码库）。

当前里程碑：**T4.1 LangGraph 主图壳 + Checkpoint** — 正式 `classroom_thread`、进程内 checkpoint、Fake decide/reply；课纲签字基线仍为 T3.2 `t32_accepted`。

## 要求

- Python `>=3.12`
- [uv](https://docs.astral.sh/uv/)

## 本地启动

在 `backend/` 目录下：

```bash
uv sync
uv run python -m app
# 默认端口 3001（API_PORT 可覆盖）；等价于 uvicorn --port 3001
```

健康检查：

```bash
curl -s http://127.0.0.1:3001/api/v1/health/live
# {"status":"ok"}

curl -s http://127.0.0.1:3001/api/v1/health/ready
# {"status":"ok","checks":{"config":"ok","database":"skipped"}}
```

### 开发登录与 `/me`（T1.1）

仅当 `APP_ENV` ∈ `local|development|dev|test`（或显式 `AUTH_DEV_LOGIN_ENABLED=true`）时开放：

```bash
# 登录：Set-Cookie la_session (HttpOnly) + la_csrf（供 X-CSRF-Token）
curl -s -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/auth/dev/login \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"usr_dev","display_name":"Dev"}'

curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/me

# 登出（状态变更须带 CSRF）
CSRF=$(grep la_csrf /tmp/la_cookies | awk '{print $7}')
curl -s -b /tmp/la_cookies -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/auth/logout \
  -H "X-CSRF-Token: $CSRF"
```

会话存储：优先 `REDIS_URL`；不可用时回退**进程内存**（**非多实例安全**，日志会标明 `backend=memory`）。

前端联调：浏览器需携带 Cookie（同源 `/api/v1` 或 Next rewrite）；变更类请求读 `la_csrf` 写入头 `X-CSRF-Token`。`GET /me` 不需要 CSRF。

### 学习目标 Goals（T2.1 / T2.2）

进程内 `GoalStore`（与 Profile/User 同风格，**重启丢失**；按 `owner_user_id` 隔离；幂等记录同 store，TTL 24h）。诊断会话钉死在 `GoalEntity.diagnostic_json`（`bank_ref=diagnostic_bank_v0_mock`）：

```bash
# 创建草稿（强制 Idempotency-Key + CSRF）
curl -s -b /tmp/la_cookies -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/goals \
  -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"raw_text":"Learn to build a RAG chatbot with citations in 4 weeks"}'

# 列表 / 详情（仅 owner；跨用户 404）
curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/goals
curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/goals/<goal_id>

# 澄清回答（draft→clarifying；歧义字段不臆造）
curl -s -b /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/goals/<goal_id>/clarify \
  -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"answers":{"tech_topic":"RAG","current_level":"beginner","target_outcome":"RAG chatbot with citations"}}'

# 进入诊断 / 拉题（draft|clarifying + tech_topic → diagnosing）
curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/goals/<goal_id>/diagnostic

# 提交答案（严格顺序；满 4 题 → plan_ready；强制 Idempotency-Key + CSRF）
curl -s -b /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/goals/<goal_id>/diagnostic/answers \
  -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"question_id":"dq_v0_01","answer":{"kind":"mcq","option_id":"A"}}'
```

未实现（后续任务）：mastery 权威写入（T5）、真 Redis SSE 扇出 / 多实例。
T3.2 课纲文案已有条件签字（`t32_accepted`）；公开灰度仍须其余门槛。

### 课堂线程 Classroom（T4.1）

进程内 `ThreadStore` + `MemoryCheckpointStore`（**重启丢失 / 非多实例**）。仅 `goal.status=active` 且已锁 `course_version_id` 可建线程；一 goal 至多一线程。图节点（编排壳 + 课堂子图薄封装，**无真实 langgraph 包**）只返回 `proposed_transition`，**不**写 DB / mastery。Fake Model：`teaching_decision_v0_fake` / `teaching_reply_v0_fake`。

```bash
# 创建课堂线程（强制 Idempotency-Key + CSRF；非 active → 422 GOAL_NOT_CONFIRMED）
curl -s -b /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/goals/<goal_id>/classroom/thread \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)"

# 线程快照（跨用户 404）
curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/classroom/threads/<thread_id>

# Fake 一轮 decide+apply+reply（事件先写入 ThreadStore，再推 SSE）
curl -s -b /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/classroom/threads/<thread_id>/turns \
  -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"message":"我觉得要先配超时。"}'

# SSE 订阅（与 REST 同一 Cookie 会话；禁止仅靠 query 长期 token）
# 断线续传：Header 或 Query `Last-Event-ID`（取有效者），从该 id **之后**重放
curl -s -N -b /tmp/la_cookies \
  -H "Last-Event-ID: evt_xxx" \
  http://127.0.0.1:3001/api/v1/classroom/threads/<thread_id>/events
```

### 课堂 SSE（T4.3）

- `GET /api/v1/classroom/threads/{thread_id}/events` → `text/event-stream`
- 首连建议帧：`snapshot_hint`（可丢；提示拉 REST 快照）
- 不可丢业务事件（如 `assistant_message` / `phase_changed` / `help_requested` / `check_result`）**先 append 再发布**（进程内 pub/sub，**非多实例**）
- 心跳：SSE comment `: ping`（默认约 15s）
- 本迭代不伪造 `mastery_updated` / `sandbox_run_updated`；`token_delta` 可省略（最终以 `assistant_message` 为准）

### 课程导入 Curriculum（T3.1）

进程内 `CurriculumStore`（与 GoalStore 同风格，**重启丢失 / 非多实例**）。导入包格式见 [`content/courses/README.md`](./content/courses/README.md)。样例包 `course_version_id` / `node_id` 与 T2.3 `catalog_v0_mock` 对齐。

```bash
# 校验 DAG + script/rubric 后写入 published（仅当前进程）
uv run python -m app.cli import-course --file content/courses/c1_llm_v0.yaml
uv run python -m app.cli import-course --file content/courses/c2_rag_v0.yaml
uv run python -m app.cli import-course --file content/courses/c3_agent_v0.yaml

# 只读查询（需已登录；仅返回 CurriculumStore 中 published）
curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/courses
curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/courses/cv_mock_c1_llm_v0
```

计划生成优先读 `CurriculumStore` published 版本；store 为空时回退 `catalog_v0_mock`（保持 T2.3 绿）。

计划预览（T2.3，诊断完成后）：

```bash
# 预览（plan_ready → awaiting_confirmation 边车）
curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/goals/<goal_id>/plan

# 确认锁版本（强制 Idempotency-Key + CSRF；不创建课堂线程）
curl -s -b /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/goals/<goal_id>/plan/confirm \
  -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"course_version_id":"cv_mock_c3_agent_v0"}'
```

## 数据权利（T8.1 · 进程内模拟）

诚实边界：**非**生产删除闭环；无真 PG / 对象存储 / 备份清除。产品口径：主系统终态目标约 72h；**不**承诺即时清备份/供应商副本。

```bash
# 导出（202；CSRF + Idempotency-Key）
curl -s -b /tmp/la_cookies -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/me/export \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)"

# 鉴权下载（短 TTL；跨用户 404；URL 不含长期 token）
curl -s -b /tmp/la_cookies "http://127.0.0.1:3001/api/v1/me/data-requests/<id>/download" -o export.json

# 删除（二次确认 confirm=DELETE；冻结写入 DELETION_IN_PROGRESS）
curl -s -b /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/me/deletion \
  -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"confirm":"DELETE"}'
```

配置：`DATA_EXPORT_DOWNLOAD_TTL_SECONDS`（默认 900，≤15m）、`DATA_RIGHTS_INLINE_PROCESS`（本地/测试默认真）。

交互文档与同源 OpenAPI：

- Swagger UI：`http://127.0.0.1:3001/docs`
- OpenAPI JSON：`http://127.0.0.1:3001/openapi.json`
- 仓库冻结副本：`openapi/openapi.yaml`

Worker（沙箱 Job，T6.1）:

```bash
# 默认 SANDBOX_BACKEND=mock：API 进程内 inline drain（与 T6.2 同步 202 兼容）
# staging E2B：SANDBOX_BACKEND=e2b + E2B_API_KEY（仅 Worker 持有）+ SANDBOX_INLINE_WORKER=false
uv run python -m app.workers.runner
```

## 沙箱后端切换（T6.1）

| 模式 | 配置 | 行为 |
| --- | --- | --- |
| local / dogfood | `SANDBOX_BACKEND=mock`（默认） | `MockSandboxAdapter`；不执行用户代码；入队后 inline Worker 推进到终态 |
| staging E2B | `SANDBOX_BACKEND=e2b` + `E2B_API_KEY` | 真供应商；API 只入队 202/`queued`；独立 Worker 领取租约并调用 E2B（强制禁网、销毁、stdout 不可信） |
| 无密钥 E2B | `SANDBOX_BACKEND=e2b` 且 `E2B_API_KEY` 空 | **fail-closed** → `503 SANDBOX_UNAVAILABLE`；**不**降级 Docker/mock |
| 关新任务 | `SANDBOX_NEW_JOBS_ENABLED=false` | 拒绝入队 `SANDBOX_UNAVAILABLE` |

弱隔离本机 Docker **永久否决**，不得配置为生产/staging 后端。

## 导出 OpenAPI

修改路由或 Pydantic 模型后，在 `backend/` 重新导出并提交 YAML：

```bash
uv run python scripts/export_openapi.py
# → openapi/openapi.yaml
```

契约测试（明镜）应以该文件与运行时 `/openapi.json` 对齐。

## 测试与质量

```bash
uv run pytest
uv run ruff check .
uv run mypy
```

或在仓库根目录执行：

```bash
bash .cursor/hooks/backend-quality.sh
```

## 配置

通过环境变量或 `.env`（勿提交真实密钥）：

| 变量 | 说明 | 默认 |
| --- | --- | --- |
| `APP_NAME` | 服务名 | `LearningAgent API` |
| `APP_ENV` | 环境 | `development` |
| `API_PREFIX` | API 前缀 | `/api/v1` |
| `API_PORT` | 监听端口 | `3001` |
| `DATABASE_URL` | 数据库（未接线） | 未设置 |
| `REDIS_URL` | Redis（会话可选） | 未设置 → 内存会话 |
| `SESSION_COOKIE_NAME` | 会话 Cookie | `la_session` |
| `CSRF_COOKIE_NAME` | CSRF Cookie | `la_csrf` |
| `SESSION_TTL_SECONDS` | 会话寿命（秒） | `3600` |
| `AUTH_DEV_LOGIN_ENABLED` | 开发登录开关 | 由 `APP_ENV` 推导 |
| `AUTH_LOGIN_RATE_LIMIT` | 登录限流次数 | `20` |
| `AUTH_LOGIN_RATE_WINDOW_SECONDS` | 限流窗口 | `60` |
| `LOG_LEVEL` | 日志级别 | `INFO` |
| `SERVICE_NAME` | 日志 `service` 字段 | `api` |
| `METRICS_ENABLED` | 是否暴露 `/metrics` | `true` |
| `OTEL_ENABLED` | OpenTelemetry 总开关 | `false` |
| `OTEL_EXPORTER` | `none` / `console` / `otlp` | `none` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | OTLP HTTP traces URL | 空 |
| `OTEL_SERVICE_NAME` | OTel `service.name` | `learningagent-api` |
| `SANDBOX_BACKEND` | `mock` / `e2b` | `mock` |
| `SANDBOX_PROVIDER` | 同上别名 | 未设置 |
| `E2B_API_KEY` | E2B Token（空则 e2b 不可用） | 空 |
| `SANDBOX_NEW_JOBS_ENABLED` | 是否允许新入队 | `true` |
| `SANDBOX_INLINE_WORKER` | API 内同步 drain | mock 默认 true |
| `SANDBOX_QUOTA_USER_RUNS_PER_DAY` | 每用户日配额 | `50` |
| `SANDBOX_QUOTA_GLOBAL_RUNS_PER_DAY` | 全局日配额 | `500` |
| `SANDBOX_QUOTA_USER_CONCURRENT` | 每用户并发 | `2` |
| `OTEL_TRACES_SAMPLER_ARG` | 采样率 0–1 | `1.0` |

运维说明：[T0.3-可观测性骨架](../docs/baseline/ops/T0.3-可观测性骨架.md)。

## 错误体

失败响应统一为（见架构 02 §4）：

```json
{
  "error": {
    "code": "UNAUTHENTICATED",
    "message": "...",
    "request_id": "req_...",
    "details": {}
  }
}
```

常见认证相关 code：`UNAUTHENTICATED`、`CSRF_FAILED`、`RATE_LIMITED`、`NOT_FOUND`（越权隐藏）。

响应头透传 / 生成 `X-Request-ID`。
