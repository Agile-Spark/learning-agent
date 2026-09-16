# LearningAgent Backend

FastAPI 模块化单体（API + Worker 共用代码库）。

当前里程碑：**T2.2** — 诊断题库与提交 API（会话鉴权沿用 T1.1；生产 IdP 未接线）。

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

未实现（后续任务）：计划预览/确认（T2.3）、正式 `classroom_thread`、mastery 写入（T5）。

交互文档与同源 OpenAPI：

- Swagger UI：`http://127.0.0.1:3001/docs`
- OpenAPI JSON：`http://127.0.0.1:3001/openapi.json`
- 仓库冻结副本：`openapi/openapi.yaml`

Worker 占位（不连沙箱 / 队列）：

```bash
uv run python -m app.workers.runner
```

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
| `OTEL_TRACES_SAMPLER_ARG` | 采样率 0–1 | `1.0` |

运维说明：[T0.3-可观测性骨架](../docs/产品文档/运维/T0.3-可观测性骨架.md)。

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
