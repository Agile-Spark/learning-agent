# LearningAgent Backend

FastAPI 模块化单体：**API + Worker 共用同一代码库**。

仓库级快速开始见根目录 [README.md](../README.md)；本文件覆盖后端安装、启动、API 约定与配置。

| 项 | 说明 |
| --- | --- |
| Python | `>=3.12` |
| 包管理 | 仅 **[uv](https://docs.astral.sh/uv/)**（`uv.lock`） |
| API 前缀 | `/api/v2` |
| 角色约定 | [AGENTS.md](./AGENTS.md) |

---

## 目录

- [要求](#要求)
- [快速启动](#快速启动)
- [数据库迁移](#数据库迁移)
- [常用 API 示例](#常用-api-示例)
- [OpenAPI](#openapi)
- [测试与质量](#测试与质量)
- [配置](#配置)
- [错误体](#错误体)

---

## 要求

- Python `>=3.12`
- [uv](https://docs.astral.sh/uv/)
- 本机可连的 PostgreSQL + Redis（由仓库根 `.env` 指向）

---

## 快速启动

在仓库根配置环境变量，并确认 Postgres / Redis 已按 `.env` 可连（勿把真实密钥提交进仓库）：

```bash
# 仓库根
cp .env.example .env
# DATABASE_URL / REDIS_URL → 127.0.0.1；PERSISTENCE_STRICT=true
# 默认不起 Compose 库容器。可选 deps：见根 README / docker-compose.deps.yml
```

在 `backend/` 下：

```bash
uv sync
# 一键：Alembic 迁移 + API（默认 2 worker）+ 后台 worker
./start.sh
# 覆盖示例：API_WORKERS=4 API_PORT=3002 ./start.sh
```

`start.sh` **不会**启动 PostgreSQL / Redis。默认会执行 `uv run alembic upgrade head`；已迁移可用 `RUN_MIGRATIONS=0` 跳过。  
启动前检查 `SANDBOX_BACKEND=e2b` 与 `E2B_API_KEY`；无强隔离执行器时不降级到 mock / Docker。  
默认 API 进程不持有模型密钥；LiteLLM 画像 Chat / 重生成由 `agent_worker` 执行。`Ctrl-C` 会统一停止 API 与 worker。

### 调试（Cursor / VS Code）

macOS 上勿用 Attach by PID（缺 `attach.dylib`）。改用 listen：

```bash
DEBUGPY_LISTEN=5678 ./start.sh
# 可选 DEBUGPY_WAIT=1：阻塞直到调试器连上
```

IDE 选择「Attach: API debugpy :5678」。`DEBUGPY_LISTEN` 会强制单进程 API。仅调 API 时也可用 launch.json 的「Launch: API」。

### 健康检查

```bash
curl -sS http://127.0.0.1:3001/api/v2/health/live
# {"status":"ok"}

curl -sS http://127.0.0.1:3001/api/v2/health/ready
# 期望：HTTP 200；checks.database=ok、redis=ok
# 依赖失败 → 503；不得长期 skipped 假绿
```

沙箱产品默认 `SANDBOX_BACKEND=e2b`。无 `E2B_API_KEY` 时 fail-closed（`503 SANDBOX_UNAVAILABLE`）。  
CI：`MODEL_GATEWAY_MODE=fake` + `PERSISTENCE_STRICT=false`。

LangGraph checkpointer（一次性）：

```bash
uv run python scripts/setup_langgraph_checkpointer.py
```

---

## 数据库迁移

```bash
export DATABASE_URL=postgresql+psycopg://learning:learning@127.0.0.1:5432/learning_agent
uv run alembic upgrade head
uv run alembic current
```

---

## 常用 API 示例

以下均使用 **`/api/v2`**。完整 path / schema 以 OpenAPI 为准。  
已废弃：`POST /auth/register`（410）、`POST /auth/dev/login`（410）。注册走邮箱验证码。

### 注册 / 登录与 `/me`

```bash
# 发送验证码（scene=register | login）
curl -s -X POST http://127.0.0.1:3001/api/v2/auth/email-codes \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@example.com","scene":"register"}'

# 校验验证码并建会话（本地邮件多为日志/开发 mailer 输出 code）
curl -s -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v2/auth/email-codes/verify \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@example.com","scene":"register","code":"<code>"}'

# 已设密码账号也可直接登录
curl -s -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v2/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@example.com","password":"password123"}'

curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v2/me

# 登出（状态变更须带 CSRF）
CSRF=$(grep la_csrf /tmp/la_cookies | awk '{print $7}')
curl -s -b /tmp/la_cookies -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v2/auth/logout \
  -H "X-CSRF-Token: $CSRF"
```

本地主路径须 `REDIS_URL` + `PERSISTENCE_STRICT=true`；禁止静默永久回退 Memory。  
前端联调：同源 `/api/backend/*`（Next rewrite → `/api/v2/*`）；变更请求带 `X-CSRF-Token`（读 `la_csrf`）。`GET /me` 不需要 CSRF。

### 学习目标 Goals

```bash
curl -s -b /tmp/la_cookies -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v2/goals \
  -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"raw_text":"Learn to build a RAG chatbot with citations in 4 weeks"}'

curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v2/goals
curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v2/goals/<goal_id>
```

后续澄清 / 诊断 / 课纲等以对话与 syllabus 路由为主（见 OpenAPI ` /api/v2/goals/{goal_id}/...`）。  
对象级授权：属主可见；跨用户统一 **404**。写操作通常需要 `Idempotency-Key` + CSRF。

### 课堂线程 Classroom

```bash
curl -s -b /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v2/classroom/threads \
  -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{"goal_id":"<goal_id>"}'

curl -s -b /tmp/la_cookies http://127.0.0.1:3001/api/v2/classroom/threads/<thread_id>

# SSE（Cookie 会话；断线续传 Last-Event-ID）
curl -s -N -b /tmp/la_cookies \
  -H "Last-Event-ID: evt_xxx" \
  http://127.0.0.1:3001/api/v2/classroom/threads/<thread_id>/events
```

### 数据权利（导出 / 删除）

```bash
curl -s -b /tmp/la_cookies -c /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v2/me/data-rights/export \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)"

curl -s -b /tmp/la_cookies \
  "http://127.0.0.1:3001/api/v2/me/data-rights/requests/<id>/download" -o export.json

curl -s -b /tmp/la_cookies -X POST http://127.0.0.1:3001/api/v2/me/data-rights/deletion \
  -H "X-CSRF-Token: $CSRF" \
  -H "Idempotency-Key: $(uuidgen)"
```

---

## OpenAPI

- 运行时：`http://127.0.0.1:3001/openapi.json`
- 仓库冻结副本：[`openapi/openapi.yaml`](./openapi/openapi.yaml)

变更路由或模型后：

```bash
uv run python scripts/export_openapi.py
# → openapi/openapi.yaml
```

契约测试应与运行时 `/openapi.json` 对齐。

---

## 测试与质量

```bash
uv run pytest
uv run ruff check .
uv run mypy
```

或在仓库根：

```bash
python3 .codex/scripts/run_quality.py backend
# 合并 / 发布加 --force
```

---

## 配置

通过仓库根 `.env`（及可选 `backend/.env`）加载；勿提交真实密钥。模板：[`../.env.example`](../.env.example)。

| 变量 | 说明 | 默认 / 约定 |
| --- | --- | --- |
| `APP_ENV` | 环境 | `local` |
| `API_PORT` | 监听端口 | `3001` |
| `DATABASE_URL` | Postgres（本地主路径必填） | `127.0.0.1:5432` |
| `REDIS_URL` | Redis 会话（本地主路径必填） | `127.0.0.1:6379` |
| `PERSISTENCE_STRICT` | 禁止静默 Memory / ready 假绿 | 本地 `true`；CI `false` |
| `MODEL_GATEWAY_MODE` | `live` \| `fake` \| `recorded` | 本地 `live`；CI `fake` |
| `MODEL_PROVIDER` / `MODEL_BASE_URL` / `MODEL_API_KEY` / `MODEL_NAME` | live 必填 | 缺省 → 业务懒失败 `503 MODEL_CONFIG_MISSING` |
| `LANGGRAPH_DATABASE_URL` | Checkpointer DSN | 可与业务库同实例 |
| `SESSION_COOKIE_NAME` | 会话 Cookie | `la_session` |
| `CSRF_COOKIE_NAME` | CSRF Cookie | `la_csrf` |
| `SANDBOX_BACKEND` | `e2b`（产品默认）/ `mock`（仅测试夹具） | `e2b` |
| `E2B_API_KEY` | E2B Token | 空则不可用 |
| `SANDBOX_NEW_JOBS_ENABLED` | 是否允许新入队 | 见 `.env.example` |
| `LOG_LEVEL` | 日志级别 | `INFO` |
| `METRICS_ENABLED` | 是否暴露 `/metrics` | `true` |
| `OTEL_ENABLED` | OpenTelemetry | `false` |

运维说明：[T0.3-可观测性骨架](../docs/baseline/ops/T0.3-可观测性骨架.md)。

真 LLM 本地狗粮：配齐 `MODEL_*` 后按对应 release 规格执行；无 key 时不得静默 Fake。

---

## 错误体

失败响应统一为：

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

工程约束与分层见 [AGENTS.md](./AGENTS.md)。
