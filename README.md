# LearningAgent

AI Learning Agent（个人中心 + 二级课堂）。研发角色与门禁见 [AGENTS.md](./AGENTS.md)、[docs/README.md](./docs/README.md)。

## 本地完整运行（MVP-5.1 主路径）

**一句话**：`docker compose up -d postgres redis` → `.env` 指向真实 URL → 宿主 `uv` 起 API、`yarn` 起前端 → `health/ready` 诚实反映 DB/Redis。

CI / 单测使用显式 Fake（见 `.github/workflows/ci.yml`），**不是**本地完整运行路径。

### 前置

- Docker / Docker Compose
- Node.js 22+ 与 **Yarn 4**（`corepack enable`）
- **uv**（后端）

### 1. 环境变量

```bash
cp .env.example .env
# 保留 DATABASE_URL / REDIS_URL / PERSISTENCE_STRICT=true
# 完整画像/课堂路径需本地填写 MODEL_*（勿提交真实密钥）
```

`.env` 仅本地使用。沙箱本轮：`SANDBOX_BACKEND=mock`（**不是** E2B 真隔离）。

### 2. 真实依赖（Postgres + Redis）

```bash
docker compose up -d postgres redis
docker compose ps   # 期望 postgres / redis healthy
```

> 警告：`docker compose down -v` 会删除本地 PG 数据卷，注册用户会丢。

### 3. 后端（uv）

```bash
cd backend
uv sync
# 迁移命令以玄武落地为准，例如：
# uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 3001
```

健康检查：

```bash
curl -sS http://127.0.0.1:3001/api/v1/health/live
curl -sS http://127.0.0.1:3001/api/v1/health/ready
# 主路径期望：HTTP 200；checks.database=ok、redis=ok（不得再永久 skipped 假绿）
# 停 Redis 后再打 ready → 期望 503 且 redis=fail
```

### 宿主端口冲突（5432 / 6379 / 3001）

若本机已有 Postgres / Redis / `uvicorn`，`127.0.0.1` **会优先打到宿主**，Compose 映射到 `0.0.0.0` 时极易「测错目标」：

- Path A：`DATABASE_URL=...@127.0.0.1:5432` 可能连到宿主库（非 Compose `learning`）
- `curl http://127.0.0.1:3001/...` 可能打到宿主 API，而非 Compose `api`

**推荐**：改走 **路径 B（全 Compose api）**，或 remap 宿主发布端口（见 [`.env.compose-path-b.example`](./.env.compose-path-b.example) 与 [W3 冒烟 runbook](./docs/initiatives/MVP-5.1/specs/云舟-MVP-5.1-W3-Compose冒烟runbook.md)）。

```bash
cp .env.compose-path-b.example /tmp/compose-path-b.env
# 默认 remap：PG 15432 / Redis 16379 / API 13001
DOCKER_BUILDKIT=0 docker compose --env-file /tmp/compose-path-b.env up -d --build postgres redis api
curl -sS http://127.0.0.1:13001/api/v1/health/ready
# 期望：database=ok redis=ok（不得 skipped 假绿）
```

可选：默认端口下 API 进 Compose（路径 B，无冲突时）：

```bash
DOCKER_BUILDKIT=0 docker compose up -d --build api
# 容器内已用 postgres/redis DNS；宿主 .env 的 127.0.0.1 URL 不会误注入
```

> 仓库 **无 Compose `web` 服务**；前端仍宿主 `yarn dev`，把 `API_INTERNAL_URL` 指到实际 API 端口即可。

可选 Worker：`docker compose --profile worker up -d --build worker`（沙箱仍 mock 时多数本地可不启）。

### 可观测性（T0.3）

- API stdout：**JSON** 日志，含 `request_id` / `route` / `latency_ms` 等。
- 指标：`GET http://127.0.0.1:3001/metrics`。
- OTel：默认关闭（`OTEL_ENABLED=false`）；详见 [T0.3](./docs/baseline/ops/T0.3-可观测性骨架.md) 与 `.env.example`。

### 4. 前端（Yarn）

```bash
cd frontend
corepack enable
yarn install --immutable
API_INTERNAL_URL=http://127.0.0.1:3001 yarn dev
```

浏览器 `http://127.0.0.1:3000` → 注册/登录主路径。

### 端口约定

| 服务 | 默认宿主端口 | 冲突时 remap 示例 |
| --- | --- | --- |
| Web (dev，非 Compose) | 3000 | — |
| API | 3001（`API_PORT`） | 13001 |
| Postgres | 5432（`POSTGRES_PORT`） | 15432 |
| Redis | 6379（`REDIS_PORT`） | 16379 |

Path B 冒烟步骤与本机验收记录：[docs/initiatives/MVP-5.1/specs/云舟-MVP-5.1-W3-Compose冒烟runbook.md](./docs/initiatives/MVP-5.1/specs/云舟-MVP-5.1-W3-Compose冒烟runbook.md)。

### 仅跑单测（非完整运行）

```bash
cd backend && uv sync && uv run pytest
# 允许 Memory / Fake；不要把该路径写成「系统已接通」
```

### 质量检查

从仓库根目录：

```bash
bash .cursor/hooks/backend-quality.sh    # uv + uv.lock
bash .cursor/hooks/frontend-quality.sh   # Yarn 4 + yarn.lock
```

本地 Hook **不能替代** CI。CI backend job 强制 `MODEL_GATEWAY_MODE=fake` + `PERSISTENCE_STRICT=false`。

## 回滚（本地）

```bash
docker compose stop postgres redis
# 或保留数据卷：
docker compose down
# 清空本地 DB（破坏性）：
# docker compose down -v
```

事故止损：`SANDBOX_NEW_JOBS_ENABLED=false`；LLM 调试可临时 `MODEL_GATEWAY_MODE=fake`（不得改 `.env.example` 默认）。
