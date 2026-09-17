# LearningAgent

AI Learning Agent（个人中心 + 二级课堂）。研发角色与门禁见 [AGENTS.md](./AGENTS.md)、[docs/README.md](./docs/README.md)。

## 本地启动（T0.1）

### 前置

- Docker / Docker Compose（可选；本机也可只跑 API）
- Node.js 22+ 与 **Yarn 4**（`corepack enable`）
- **uv**（后端）

### 1. 环境变量

```bash
cp .env.example .env
```

`.env` 仅本地使用，**禁止**写入真实生产密钥。模型 / 沙箱 / OIDC 密钥通过本机或 Secret Store 注入。

### 2. 后端 API

```bash
# 可选：本地 Postgres / Redis
docker compose up -d postgres redis

cd backend
uv sync
uv run python -m app
# 默认端口 3001（可用环境变量 API_PORT 覆盖）

# 或镜像（backend 已就绪后）：
# docker compose up -d --build api
# 可选 Worker：docker compose --profile worker up -d --build worker
```

健康检查：`GET http://127.0.0.1:3001/api/v1/health/live` → `{ "status": "ok" }`。

### 可观测性（T0.3）

- API stdout：**JSON** 日志，含 `request_id` / `route` / `latency_ms` 等；可用同一 `X-Request-ID` 串联。
- 指标：`GET http://127.0.0.1:3001/metrics`（Prometheus 文本；延迟直方图 + 5xx 计数）。
- OTel：默认关闭（`OTEL_ENABLED=false`）；详见 [T0.3 运维短文](./docs/baseline/ops/T0.3-可观测性骨架.md) 与 `.env.example`。

```bash
curl -s -H 'X-Request-ID: req_demo_001' http://127.0.0.1:3001/api/v1/health/live
curl -s http://127.0.0.1:3001/metrics | grep http_request_duration
```

### 3. 前端

```bash
cd frontend
corepack enable
yarn install --immutable
API_INTERNAL_URL=http://127.0.0.1:3001 yarn dev
```

浏览器访问默认 `http://127.0.0.1:3000`。前端 rewrite：`/api/backend/health/live` → 后端 `/api/v1/health/live`。

### 端口约定

| 服务 | 端口 |
| --- | --- |
| API | 3001 |
| Postgres | 5432 |
| Redis | 6379 |
| Web (dev) | 3000 |

### 质量检查

从仓库根目录：

```bash
bash .cursor/hooks/frontend-quality.sh   # Yarn 4 + yarn.lock
bash .cursor/hooks/backend-quality.sh    # uv + uv.lock
```

有 `frontend/` / `backend/` 代码时不得因 cwd 在根而跳过。

## 回滚（本地）

```bash
docker compose down
# 数据卷：docker compose down -v   # 会清空本地 PG 数据
```
# LearningAgent
