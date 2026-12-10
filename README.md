# LearningAgent

面向 AI 工程师与软件开发者的**项目型 AI 学习导师**：澄清目标 → 能力诊断 → 个性化课堂 → 代码练习与验收。

> 帮助开发者从「想学」走到「能交付」——以可运行、可解释的真实项目作为学习结果，而不是聊天轮数。

| 项 | 说明 |
| --- | --- |
| 状态 | 本地可运行的研发中产品（非生产公开发布） |
| 仓库结构 | Monorepo：`backend/`（FastAPI）+ `frontend/`（Next.js） |
| 现行文档 | [docs/README.md](./docs/README.md) · 研发约定 [AGENTS.md](./AGENTS.md) |

---

## 目录

- [功能概览](#功能概览)
- [技术栈](#技术栈)
- [仓库结构](#仓库结构)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [开发指南](#开发指南)
- [测试与质量](#测试与质量)
- [可观测性](#可观测性)
- [文档与贡献](#文档与贡献)
- [许可证](#许可证)

---

## 功能概览

- **学习目标**：创建与澄清目标、能力诊断、课纲生成与确认
- **个人中心**：学习者画像、账号设置、中英文界面
- **二级课堂**：线程 / 事件流、教学回合、审批与沙箱执行（默认 E2B 强隔离）
- **练习与项目**：代码练习、项目阶段提交与验收路径
- **数据权利**：导出 / 删除等属主数据操作（按产品范围）

产品基线见 [docs/baseline/product](./docs/baseline/product/)。

---

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Next.js（App Router）、TypeScript、Tailwind CSS v4、HeroUI、TanStack Query、Jotai、Yarn 4 |
| 后端 | Python ≥ 3.12、FastAPI、SQLAlchemy、Alembic、**uv** |
| 数据 | PostgreSQL（建议含 pgvector）、Redis |
| Agent / 模型 | LangGraph、LiteLLM（经 ModelGateway；本地默认 `live`，CI 用 `fake`） |
| 沙箱 | E2B（产品默认；无密钥时 fail-closed，不降级为未隔离执行） |

---

## 仓库结构

```text
learning-agent/
├── backend/           # FastAPI API + Worker
├── frontend/          # Next.js Web
├── docs/              # 产品 / 架构 / 发布文档（三轨：baseline · initiatives · releases）
├── docker-compose.yml # 可选容器化 API（默认不含库）
├── docker-compose.deps.yml  # 可选 Postgres/Redis（开发便利）
├── .env.example       # 本地环境变量模板
└── AGENTS.md          # 研发角色与门禁入口
```

---

## 环境要求

- **Node.js** 22+，并通过 Corepack 启用 **Yarn 4**（`packageManager` 锁定在 `frontend/package.json`）
- **[uv](https://docs.astral.sh/uv/)**（后端唯一包管理器）
- 本机可连的 **PostgreSQL** 与 **Redis**（推荐直接装在宿主；见下方可选 Compose deps）
- Docker / Compose（仅在需要容器化 API 或可选依赖容器时）

---

## 快速开始

本地完整路径：**真实 Postgres + Redis** → 宿主 `uv` 起 API → `yarn` 起前端。  
`health/ready` 应诚实反映依赖（`database` / `redis` 为 `ok`，不得长期 `skipped` / Memory 假绿）。

### 1. 克隆并配置环境变量

```bash
git clone <repo-url> learning-agent
cd learning-agent
cp .env.example .env
```

至少确认：

- `DATABASE_URL` / `REDIS_URL` 指向本机实例
- `PERSISTENCE_STRICT=true`（本地主路径）
- 完整画像 / 课堂路径需填写 `MODEL_*`；沙箱需 `E2B_API_KEY`（**勿提交真实密钥**）

### 2. 准备 Postgres 与 Redis

确认本机服务已按 `.env` 可连。

若本机尚无库，可用可选 deps（开发便利，≠ 验收签字路径）：

```bash
docker compose -f docker-compose.yml -f docker-compose.deps.yml up -d postgres redis
docker compose -f docker-compose.yml -f docker-compose.deps.yml ps
```

> 警告：`docker compose ... down -v` 会删除 deps 的 Postgres 数据卷。

### 3. 启动后端

```bash
cd backend
uv sync
uv run alembic upgrade head
# 推荐：一键 API + worker（含迁移）
./start.sh
# 或仅 API：
# uv run uvicorn app.main:app --host 127.0.0.1 --port 3001
```

健康检查（当前 API 前缀为 **`/api/v2`**）：

```bash
curl -sS http://127.0.0.1:3001/api/v2/health/live
curl -sS http://127.0.0.1:3001/api/v2/health/ready
# 期望：HTTP 200；checks.database=ok、redis=ok
```

首次使用 LangGraph checkpoint 时可执行：

```bash
cd backend
uv run python scripts/setup_langgraph_checkpointer.py
```

### 4. 启动前端

```bash
cd frontend
corepack enable
yarn install --immutable
API_INTERNAL_URL=http://127.0.0.1:3001 yarn dev
```

浏览器打开 [http://127.0.0.1:3000](http://127.0.0.1:3000)，走邮箱验证码注册 / 登录主路径。  
前端经同源 `/api/backend/*` rewrite 到后端 `/api/v2/*`。

### 端口约定

| 服务 | 默认宿主端口 | deps / Path B 示例 |
| --- | --- | --- |
| Web（`yarn dev`） | 3000 | — |
| API | 3001（`API_PORT`） | 13001 |
| Postgres | 5432（`POSTGRES_PORT`） | 15432 |
| Redis | 6379（`REDIS_PORT`） | 16379 |

---

## 配置说明

| 变量 | 作用 |
| --- | --- |
| `DATABASE_URL` | Postgres（本地主路径必填） |
| `REDIS_URL` | Redis 会话 / 协调（本地主路径必填） |
| `PERSISTENCE_STRICT` | `true`：禁止静默 Memory 回退与 ready 假绿 |
| `MODEL_GATEWAY_MODE` | `live` / `fake` / `recorded`（本地默认 live；CI fake） |
| `MODEL_*` | live 模式下的供应商配置 |
| `SANDBOX_BACKEND` | 产品默认 `e2b` |
| `E2B_API_KEY` | 缺失时练习 fail-closed（`503 SANDBOX_UNAVAILABLE`） |
| `API_INTERNAL_URL` | 前端 SSR / rewrite 目标，默认 `http://127.0.0.1:3001` |

完整注释模板见 [`.env.example`](./.env.example)；后端细节见 [backend/README.md](./backend/README.md)。

**沙箱**：没有 `E2B_API_KEY` 时不会降级成未隔离执行，也不会把结果记成通过。  
事故止损可设 `SANDBOX_NEW_JOBS_ENABLED=false`；LLM 调试可临时 `MODEL_GATEWAY_MODE=fake`（不要改 `.env.example` 默认值）。

---

## 开发指南

### 后端

详见 [backend/README.md](./backend/README.md) 与 [backend/AGENTS.md](./backend/AGENTS.md)。

```bash
cd backend
uv sync
./start.sh                          # API + workers
# DEBUGPY_LISTEN=5678 ./start.sh    # IDE attach :5678
uv run python scripts/export_openapi.py   # 变更路由后导出契约
```

### 前端

详见 [frontend/AGENTS.md](./frontend/AGENTS.md)。

```bash
cd frontend
yarn install --immutable
yarn dev
yarn lint && yarn typecheck && yarn test
```

### 可选：容器化 API（仍连宿主库）

默认 [`docker-compose.yml`](./docker-compose.yml) **不含**库服务。容器访问宿主请用 `host.docker.internal`：

```bash
# .env 中 DATABASE_URL / REDIS_URL 主机改为 host.docker.internal
DOCKER_BUILDKIT=0 docker compose up -d --build api
curl -sS http://127.0.0.1:3001/api/v2/health/ready
```

可选 Worker：`docker compose --profile worker up -d --build worker`。  
仓库 **无** Compose `web` 服务；前端始终用宿主 `yarn dev`。

端口冲突时可用 Path B（[`backend/.env.compose-path-b.example`](./backend/.env.compose-path-b.example) + deps merge）。口径说明见 [docs/releases/MVP-5.2](./docs/releases/MVP-5.2/)。

### 本地回滚

```bash
docker compose stop api
# 若用过可选 deps：
docker compose -f docker-compose.yml -f docker-compose.deps.yml down
# 破坏性清库：加 -v
```

---

## 测试与质量

```bash
# 后端单测（允许 Memory / Fake；≠「系统已接通」）
cd backend && uv sync && uv run pytest

# 统一质量门禁（仓库根）
python3 .codex/scripts/run_quality.py backend
python3 .codex/scripts/run_quality.py frontend
```

合并 / 发布检查加 `--force`。本地 Hook **不能替代** CI。  
CI backend job 强制 `MODEL_GATEWAY_MODE=fake` + `PERSISTENCE_STRICT=false`（见 [`.github/workflows/ci.yml`](./.github/workflows/ci.yml)）。

---

## 可观测性

- API stdout：**JSON** 日志（`request_id` / `route` / `latency_ms` 等）
- 指标：`GET http://127.0.0.1:3001/metrics`
- OTel：默认关闭（`OTEL_ENABLED=false`）

说明：[docs/baseline/ops/T0.3-可观测性骨架.md](./docs/baseline/ops/T0.3-可观测性骨架.md)

---

## 文档与贡献

| 资源 | 链接 |
| --- | --- |
| 文档总览 | [docs/README.md](./docs/README.md) |
| 现行基线 | [docs/baseline/](./docs/baseline/) |
| 开放项 | [docs/baseline/architecture/OPEN-ITEMS.md](./docs/baseline/architecture/OPEN-ITEMS.md) |
| 研发角色 / 门禁 | [AGENTS.md](./AGENTS.md) · [.codex/TEAM.md](./.codex/TEAM.md) |
| OpenAPI | `backend/openapi/openapi.yaml` · 运行时 `/openapi.json` |

欢迎通过 Issue / PR 参与。提交前请：

1. 变更限制在明确范围内，不提交 `.env` 或密钥
2. 后端仅用 **uv**，前端仅用 **Yarn 4**（禁止 npm / pnpm / poetry 主流程）
3. 按影响运行对应 `run_quality.py`；涉及 API 时更新并导出 OpenAPI
4. 新增产品行为须按团队文档流程确认（见 `docs/` 与 `.codex/rules/`）

类生产 Compose 参考：[`docker-compose.staging.example.yml`](./docker-compose.staging.example.yml)（正式生产部署不在当前范围）。

---

## 许可证

本仓库暂未附带开源许可证文件。使用、分发或二次开发前请先与维护者确认授权条款；确认后将补充 `LICENSE`。
