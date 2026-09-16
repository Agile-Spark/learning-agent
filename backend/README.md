# LearningAgent Backend

FastAPI 模块化单体（API + Worker 共用代码库）。

当前里程碑：**T0.3** — 可观测性骨架（JSON 日志 / `/metrics` / OTel 占位）；P0 业务路由多为 `501 NOT_IMPLEMENTED` stub。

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
| `DATABASE_URL` | 数据库（未接线） | 未设置 |
| `REDIS_URL` | Redis（未接线） | 未设置 |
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
    "code": "NOT_IMPLEMENTED",
    "message": "...",
    "request_id": "req_...",
    "details": {}
  }
}
```

响应头透传 / 生成 `X-Request-ID`。
