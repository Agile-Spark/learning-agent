# LearningAgent

AI Learning Agent（个人中心 + 二级课堂）。研发角色与门禁见 [AGENTS.md](./AGENTS.md)、[docs/README.md](./docs/README.md)。

## 本地完整运行（MVP-5.2 / H3-a 主路径）

**一句话**：本机（或 `.env` 已指向的）**真实 Postgres + Redis** → 宿主 `uv` 起 API、`yarn` 起前端 → `health/ready` 诚实反映 DB/Redis。

> **H3-a**：禁止用 Compose 再起 `postgres`/`redis` 镜像当作签字依赖。见 [H3-a 口径](./docs/releases/MVP-5.2/reviews/北辰-MVP-5.2-H3a本地依赖狗粮口径.md)。  
> 可选起库（开发便利，≠ 签字）：[`docker-compose.deps.yml`](./docker-compose.deps.yml)。  
> 正式生产部署 **不在本轮**；类生产参考见 [`docker-compose.staging.example.yml`](./docker-compose.staging.example.yml)。

CI / 单测使用显式 Fake（见 `.github/workflows/ci.yml`），**不是**本地完整运行路径。

### 前置

- 本机可连的 Postgres（建议含 pgvector）与 Redis，或自行安装
- Docker / Docker Compose（仅在需要容器化 API 或可选 deps 时）
- Node.js 22+ 与 **Yarn 4**（`corepack enable`）
- **uv**（后端）

### 1. 环境变量

```bash
cp .env.example .env
# 填写 DATABASE_URL / REDIS_URL 指向本机实例；保留 PERSISTENCE_STRICT=true
# 完整画像/课堂路径需本地填写 MODEL_*（勿提交真实密钥）
```

`.env` 仅本地使用。产品默认 `SANDBOX_BACKEND=e2b`。没有 `E2B_API_KEY` 时练习返回 `503 SANDBOX_UNAVAILABLE`，不会降级成未隔离执行，也不会把结果记成通过。

### 2. 真实依赖（Postgres + Redis）

确认本机服务已按 `.env` 可连（**不要**默认执行 `docker compose up postgres redis`）。

若本机尚无库、仅作开发便利（**≠ H3-a**）：

```bash
docker compose -f docker-compose.yml -f docker-compose.deps.yml up -d postgres redis
docker compose -f docker-compose.yml -f docker-compose.deps.yml ps
# 然后将 .env 的 DATABASE_URL / REDIS_URL 指到映射端口（默认 5432/6379）
```

> 警告：`docker compose ... down -v` 会删除 deps 的 PG 数据卷。

### 3. 后端（uv · 推荐）

```bash
cd backend
uv sync
# uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 3001
```

健康检查：

```bash
curl -sS http://127.0.0.1:3001/api/v1/health/live
curl -sS http://127.0.0.1:3001/api/v1/health/ready
# 主路径期望：HTTP 200；checks.database=ok、redis=ok（不得 skipped / Memory 假绿）
```

### 可选：容器化 API（仍连宿主库）

默认 [`docker-compose.yml`](./docker-compose.yml) **不含**库服务。容器内访问宿主须用 `host.docker.internal`（已配置 `extra_hosts: host-gateway`，Linux/Desktop 均可）：

```bash
# .env 中 DATABASE_URL / REDIS_URL 主机改为 host.docker.internal（勿用 127.0.0.1）
DOCKER_BUILDKIT=0 docker compose up -d --build api
curl -sS http://127.0.0.1:3001/api/v1/health/ready
```

可选 Worker：`docker compose --profile worker up -d --build worker`。

### 可选 deps / Path B（≠ H3-a）

本机端口冲突或需要「库 + api 同 Compose 网」时：

```bash
cp .env.compose-path-b.example /tmp/compose-path-b.env
# 默认 remap：PG 15432 / Redis 16379 / API 13001
DOCKER_BUILDKIT=0 docker compose -f docker-compose.yml -f docker-compose.deps.yml \
  --env-file /tmp/compose-path-b.env up -d --build postgres redis api
curl -sS http://127.0.0.1:13001/api/v1/health/ready
```

历史冒烟记录（口径已过时，仅作命令参考）：[releases W3 runbook](./docs/releases/MVP-5.1/specs/云舟-MVP-5.1-W3-Compose冒烟runbook.md) · [ERRATA](./docs/releases/MVP-5.1/ERRATA.md)。

> 仓库 **无 Compose `web` 服务**；前端仍宿主 `yarn dev`。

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

| 服务 | 默认宿主端口 | deps/Path B remap 示例 |
| --- | --- | --- |
| Web (dev，非 Compose) | 3000 | — |
| API | 3001（`API_PORT`） | 13001 |
| Postgres（宿主或可选 deps） | 5432（`POSTGRES_PORT`） | 15432 |
| Redis（宿主或可选 deps） | 6379（`REDIS_PORT`） | 16379 |

### 仅跑单测（非完整运行）

```bash
cd backend && uv sync && uv run pytest
# 允许 Memory / Fake；不要把该路径写成「系统已接通」
```

### 质量检查

从仓库根目录：

```bash
python3 .codex/scripts/run_quality.py backend    # uv + uv.lock
python3 .codex/scripts/run_quality.py frontend   # Yarn 4 + yarn.lock
```

合并/发布检查加 `--force`，强制实际执行。本地 Hook **不能替代** CI。CI backend job 强制 `MODEL_GATEWAY_MODE=fake` + `PERSISTENCE_STRICT=false`。

## 回滚（本地）

```bash
docker compose stop api
# 若曾用可选 deps：
docker compose -f docker-compose.yml -f docker-compose.deps.yml down
# 清空 deps PG 卷（破坏性）：
# docker compose -f docker-compose.yml -f docker-compose.deps.yml down -v
```

事故止损：`SANDBOX_NEW_JOBS_ENABLED=false`；LLM 调试可临时 `MODEL_GATEWAY_MODE=fake`（不得改 `.env.example` 默认）。
