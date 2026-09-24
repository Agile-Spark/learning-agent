# LearningAgent Backend

FastAPI 模块化单体（API + Worker 共用代码库）。

当前里程碑：**MVP-5.1** — Auth/会话、PG+Redis 持久化、画像 Chat + 课堂 decide/reply 经 **ModelGateway**（本地默认 `live`；CI `fake`）。Judge / 沙箱本版不强制切真。

## 要求

- Python `>=3.12`
- [uv](https://docs.astral.sh/uv/)

## 本地启动（MVP-5.2 / H3-a）

先在仓库根复制 env，并确认 **本机 Postgres + Redis** 已按 `.env` 可连（无真实密钥进仓库）：

```bash
# 仓库根
cp .env.example .env   # DATABASE_URL / REDIS_URL → 127.0.0.1；PERSISTENCE_STRICT=true
# 默认不起 Compose 库容器（H3-a）。可选 deps（≠ 签字）：见根 README / docker-compose.deps.yml
```

在 `backend/` 目录下：

```bash
uv sync
# 一键执行 Alembic 迁移，并启动 API（默认 2 个 API worker）及两个后台 worker
./start.sh
# API_WORKERS、API_HOST、API_PORT 均可覆盖
# 例如：API_WORKERS=4 API_PORT=3002 ./start.sh
```

`start.sh` 不会启动 PostgreSQL 或 Redis；这两个依赖必须已经在本机运行。脚本默认执行 `uv run alembic upgrade head`，已完成迁移时可用 `RUN_MIGRATIONS=0` 跳过。脚本还会在启动进程前检查 `SANDBOX_BACKEND=e2b` 和 `E2B_API_KEY`；没有强隔离执行器时不会降级到 mock 或 Docker。默认 API 不持有模型密钥；当前画像 Chat 仍由 API 直接调用模型时，本地可显式使用 `LOCAL_DIRECT_MODEL_ACCESS=1 ./start.sh` 联调，这会跳过 API 密钥矩阵，仅限本地使用。脚本会统一转发停止信号，按 `Ctrl-C` 可同时停止 API 与两个 worker。

本地调试（Cursor / VS Code）：当前 Cursor 自带 debugpy 在 macOS 上缺少 `attach.dylib`，**不要用 Attach by PID**。改用 listen 端口：

```bash
DEBUGPY_LISTEN=5678 LOCAL_DIRECT_MODEL_ACCESS=1 ./start.sh
# 可选 DEBUGPY_WAIT=1：启动后阻塞直到调试器连上
```

然后在 IDE 运行「Attach: API debugpy :5678」。`DEBUGPY_LISTEN` 会强制单进程 API（忽略多 worker）。仅调 API、不起 worker 时，也可直接用 launch.json 的「Launch: API」。

健康检查：

```bash
curl -sS http://127.0.0.1:3001/api/v1/health/live
# {"status":"ok"}

curl -sS http://127.0.0.1:3001/api/v1/health/ready
# 主路径期望（T-BE-4）：HTTP 200；checks.database=ok、redis=ok
# 不得再永久 database=skipped 假绿；依赖失败 → 503
```

沙箱产品默认：`SANDBOX_BACKEND=e2b`。没有 `E2B_API_KEY` 时 fail-closed（`503 SANDBOX_UNAVAILABLE`），不把未隔离执行记为通过。CI 显式 `MODEL_GATEWAY_MODE=fake` + `PERSISTENCE_STRICT=false`。

### 数据库迁移

```bash
# 需 DATABASE_URL 指向可写 Postgres（宿主或可选 deps 映射端口）
export DATABASE_URL=postgresql+psycopg://learning:learning@127.0.0.1:5432/learning_agent
uv run alembic upgrade head
uv run alembic current
```

### 注册 / 登录与 `/me`（MVP-5.1）

`POST /auth/dev/login` **已废弃**（全环境 410）。正式入口：

```bash
# 注册（自动登录：Set-Cookie la_session + la_csrf）
curl -s -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@example.com","password":"password123","display_name":"Dev"}'

# 或登录
curl -s -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@example.com","password":"password123"}'

curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/me

# 登出（状态变更须带 CSRF）
CSRF=$(grep la_csrf /tmp/la_cookies | awk '{print $7}')
curl -s -b /tmp/la_cookies -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/auth/logout \
  -H "X-CSRF-Token: $CSRF"
```

会话存储（MVP-5.1）：本地主路径须设 `REDIS_URL` + `PERSISTENCE_STRICT=true`；**禁止**静默永久回退 Memory（T-BE-3）。仅 CI/单测或显式 `PERSISTENCE_STRICT=false` 可用 Memory。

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

进程内 `ThreadStore` + `MemoryCheckpointStore`（**重启丢失 / 非多实例**）。仅 `goal.status=active` 且已锁 `course_version_id` 可建线程；一 goal 至多一线程。图节点只返回 `proposed_transition`，**不**写 DB / mastery。ModelGateway：`MODEL_GATEWAY_MODE=live` → `teaching_*_v0_live`；CI/`fake` → `teaching_*_v0_fake`。

```bash
# 创建课堂线程（强制 Idempotency-Key + CSRF；非 active → 422 GOAL_NOT_CONFIRMED）
curl -s -b /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v1/goals/<goal_id>/classroom/thread \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)"

# 线程快照（跨用户 404）
curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v1/classroom/threads/<thread_id>

# 一轮 decide+apply+reply（Gateway live/fake 由 env；事件先写入 ThreadStore，再推 SSE）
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
# 产品默认 SANDBOX_BACKEND=e2b。没有 E2B_API_KEY 时 fail-closed，不在 API 进程里执行代码。
# 有密钥：SANDBOX_INLINE_WORKER=false，由独立 Worker 调用 E2B。
uv run python -m app.workers.runner
```

## 沙箱后端切换（T6.1）

| 模式 | 配置 | 行为 |
| --- | --- | --- |
| local / dogfood | `SANDBOX_BACKEND=e2b`（默认）+ `E2B_API_KEY` | 独立 Worker 调用 E2B（强制禁网、销毁、stdout 不可信）。无密钥则为下一行 |
| staging E2B | `SANDBOX_BACKEND=e2b` + `E2B_API_KEY` | 同上。本轮不因此关闭对外灰度 |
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
| `DATABASE_URL` | Postgres（本地主路径必填） | Compose → `127.0.0.1:5432` |
| `REDIS_URL` | Redis 会话（本地主路径必填） | Compose → `127.0.0.1:6379` |
| `PERSISTENCE_STRICT` | 禁止静默 Memory / ready 假绿 | 本地 `true`；CI `false` |
| `MODEL_GATEWAY_MODE` | `live` \| `fake` \| `recorded` | 本地 `live`；CI `fake` |
| `MODEL_PROVIDER` | LLM Provider | `openai_compatible` |
| `MODEL_BASE_URL` / `MODEL_API_KEY` / `MODEL_NAME` | live 必填（本地填，勿提交） | 空 → 业务懒失败 `503 MODEL_CONFIG_MISSING` |

### 真 LLM 狗粮（本地）

- **无 key**：`MODEL_GATEWAY_MODE=live` 且缺 `MODEL_*` → 画像/课堂调用返回 **503 `MODEL_CONFIG_MISSING`**（禁止静默 Fake）。自动化：`uv run pytest tests/test_model_gateway_t_ai1.py -q`。
- **有 key**：配齐 `.env` 中 `MODEL_BASE_URL` / `MODEL_API_KEY` / `MODEL_NAME` 后按 [玄武-MVP-5.1-W3-真LLM狗粮步骤](../docs/initiatives/MVP-5.1/specs/玄武-MVP-5.1-W3-真LLM狗粮步骤.md) 跑 DF-01..05。
- CI / 单测强制 Fake：`MODEL_GATEWAY_MODE=fake`（`tests/conftest.py` 已设）。

| `SESSION_COOKIE_NAME` | 会话 Cookie | `la_session` |
| `CSRF_COOKIE_NAME` | CSRF Cookie | `la_csrf` |
| `SESSION_TTL_SECONDS` | 会话寿命（秒） | `3600` |
| `AUTH_LOGIN_RATE_LIMIT` | 登录/注册限流次数 | `20` |
| `AUTH_LOGIN_RATE_WINDOW_SECONDS` | 限流窗口 | `60` |
| `LOG_LEVEL` | 日志级别 | `INFO` |
| `SERVICE_NAME` | 日志 `service` 字段 | `api` |
| `METRICS_ENABLED` | 是否暴露 `/metrics` | `true` |
| `OTEL_ENABLED` | OpenTelemetry 总开关 | `false` |
| `OTEL_EXPORTER` | `none` / `console` / `otlp` | `none` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | OTLP HTTP traces URL | 空 |
| `OTEL_SERVICE_NAME` | OTel `service.name` | `learningagent-api` |
| `SANDBOX_BACKEND` | `e2b`（产品默认）/ `mock`（仅测试夹具） | `e2b` |
| `SANDBOX_PROVIDER` | 同上别名 | 未设置 |
| `E2B_API_KEY` | E2B Token（空则 e2b 不可用） | 空 |
| `SANDBOX_NEW_JOBS_ENABLED` | 是否允许新入队 | `false`（硬限制验收前保持关闭） |
| `SANDBOX_HARD_LIMITS_VERIFIED` | 是否已验证 CPU/内存/磁盘/进程硬限制 | `false` |
| `SANDBOX_RESULT_INGEST_TOKEN` | Sandbox Worker 结果摄取凭证 | 空 |
| `SANDBOX_RESULT_INGEST_BASE_URL` | Sandbox Worker 内部结果摄取 API 地址 | `http://127.0.0.1:3001` |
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
