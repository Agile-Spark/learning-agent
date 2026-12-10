# LearningAgent

<p align="center">
  <img src="frontend/public/logo.png" alt="LearningAgent" width="120" />
</p>

<p align="center">
  <strong>项目型 AI 学习导师</strong> · 面向 AI 工程师与软件开发者<br/>
  <em>From “想学” to “能交付” — learn by shipping real, explainable projects.</em>
</p>

<p align="center">
  <a href="https://github.com/Agile-Spark/learning-agent/actions/workflows/ci.yml"><img src="https://github.com/Agile-Spark/learning-agent/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/Python-≥3.12-blue" alt="Python" />
  <img src="https://img.shields.io/badge/Node.js-22+-green" alt="Node.js" />
  <img src="https://img.shields.io/badge/API-/api/v2-orange" alt="API v2" />
  <img src="https://img.shields.io/badge/license-TBD-lightgrey" alt="License TBD" />
</p>

面向开发者的 **AI Learning Tutor**：澄清目标 → 能力诊断 → 个性化课堂 → 代码练习与项目验收。  
最小价值单位不是聊天轮数，而是**用户完成一个可运行、可解释、可迁移的目标项目**。

| 项 | 说明 |
| --- | --- |
| 组织 | [Agile-Spark](https://github.com/Agile-Spark) |
| 仓库 | [github.com/Agile-Spark/learning-agent](https://github.com/Agile-Spark/learning-agent) |
| 状态 | 本地可运行的研发中产品（**非**生产公开发布 / 公开灰度） |
| 结构 | Monorepo：`backend/`（FastAPI）+ `frontend/`（Next.js） |
| 文档 | [docs/README.md](./docs/README.md) · 研发约定 [AGENTS.md](./AGENTS.md) |

---

## 目录

- [为什么做](#为什么做)
- [功能概览](#功能概览)
- [学习主路径](#学习主路径)
- [系统架构](#系统架构)
- [技术栈](#技术栈)
- [仓库结构](#仓库结构)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [开发指南](#开发指南)
- [测试与质量](#测试与质量)
- [可观测性](#可观测性)
- [安全说明](#安全说明)
- [文档与路线](#文档与路线)
- [贡献](#贡献)
- [许可证](#许可证)

---

## 为什么做

通用「全龄 AI 私教」同时拉高语言、合规与教学复杂度。本项目收窄为技术学习垂直场景：

- 目标用户：AI 工程师、后端 / 前端 / 全栈与独立开发者
- 结果可验证：代码能否运行、测试能否通过、设计取舍能否讲清
- 执行可隔离：练习默认走 E2B 沙箱；无密钥时 **fail-closed**，不把未隔离执行记成通过

产品基线：[docs/baseline/product](./docs/baseline/product/)。

---

## 功能概览

- **学习目标**：创建与澄清、能力诊断、课纲生成与确认
- **个人中心**：学习者画像、账号设置、中 / 英文界面
- **二级课堂**：线程与事件流、教学回合、审批与沙箱执行
- **练习与项目**：代码练习、项目阶段提交与验收路径
- **数据权利**：属主导出 / 删除等（按产品范围）

---

## 学习主路径

```text
目标澄清 → 能力诊断 → 技能 / 课纲 → 个性化教学
    → 代码练习（沙箱）→ 变式评测 → 薄弱点补强
    → 项目验收 → 复习与迁移
```

前端入口默认：邮箱验证码注册 / 登录 → 个人中心 / 学习目标 → 课堂与练习。  
浏览器经同源 `/api/backend/*` rewrite 到后端 `/api/v2/*`。

---

## 系统架构

```mermaid
flowchart LR
  Browser["Browser<br/>Next.js :3000"] -->|/api/backend/*| API["API<br/>FastAPI /api/v2 :3001"]
  API --> PG[(PostgreSQL)]
  API --> Redis[(Redis)]
  API --> AW["agent_worker"]
  API --> SW["sandbox_worker"]
  AW --> LLM["ModelGateway / LiteLLM"]
  SW --> E2B["E2B Sandbox"]
  AW --> PG
  SW --> PG
```

- API 默认不持有模型 / E2B 密钥；由 worker 进程持有并执行
- 会话与 CSRF：`la_session` + `la_csrf`（`X-CSRF-Token`）
- 更细架构见 [docs/baseline/architecture](./docs/baseline/architecture/)

---

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Next.js（App Router）、TypeScript、Tailwind CSS v4、HeroUI、TanStack Query、Jotai、Yarn 4 |
| 后端 | Python ≥ 3.12、FastAPI、SQLAlchemy、Alembic、**uv** |
| 数据 | PostgreSQL（建议含 pgvector）、Redis |
| Agent / 模型 | LangGraph、LiteLLM（经 ModelGateway；本地默认 `live`，CI 用 `fake`） |
| 沙箱 | E2B（产品默认；无密钥 fail-closed） |
| CI | GitHub Actions（[`.github/workflows/ci.yml`](./.github/workflows/ci.yml)） |

---

## 仓库结构

```text
learning-agent/
├── backend/                 # FastAPI API + Worker
│   ├── app/                 # 领域 / 应用 / 适配器 / 入口
│   ├── alembic/             # 数据库迁移
│   ├── openapi/             # 冻结 OpenAPI 契约
│   └── README.md
├── frontend/                # Next.js Web
│   ├── src/app|views|...
│   └── README.md
├── docs/                    # baseline · initiatives · releases
├── docker-compose.yml       # 可选容器化 API（默认不含库）
├── docker-compose.deps.yml  # 可选 Postgres / Redis
├── .env.example             # 本地环境变量模板
├── AGENTS.md                # 研发角色与门禁入口
└── README.md
```

---

## 环境要求

- **Node.js** 22+，Corepack 启用 **Yarn 4**
- **[uv](https://docs.astral.sh/uv/)**（后端唯一包管理器）
- 本机可连的 **PostgreSQL** 与 **Redis**
- Docker / Compose（仅在需要容器化 API 或可选 deps 时）

---

## 快速开始

本地完整路径：**真实 Postgres + Redis** → 宿主 `uv` 起 API → `yarn` 起前端。  
`/api/v2/health/ready` 应诚实反映依赖（`database` / `redis` = `ok`，不得长期 `skipped` / Memory 假绿）。

### 1. 克隆并配置环境变量

```bash
git clone https://github.com/Agile-Spark/learning-agent.git
cd learning-agent
cp .env.example .env
```

至少确认：

- `DATABASE_URL` / `REDIS_URL` 指向本机实例
- `PERSISTENCE_STRICT=true`（本地主路径）
- 完整画像 / 课堂路径填写 `MODEL_*`；沙箱填写 `E2B_API_KEY`（**勿提交真实密钥**）

### 2. 准备 Postgres 与 Redis

确认本机服务已按 `.env` 可连。

若本机尚无库，可用可选 deps（开发便利）：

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
./start.sh
# 或仅 API：uv run uvicorn app.main:app --host 127.0.0.1 --port 3001
```

健康检查：

```bash
curl -sS http://127.0.0.1:3001/api/v2/health/live
curl -sS http://127.0.0.1:3001/api/v2/health/ready
# 期望：HTTP 200；checks.database=ok、redis=ok
```

首次初始化 LangGraph checkpoint：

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

打开 [http://127.0.0.1:3000](http://127.0.0.1:3000)。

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

完整模板：[`.env.example`](./.env.example) · 后端细节：[backend/README.md](./backend/README.md)

事故止损：`SANDBOX_NEW_JOBS_ENABLED=false`；LLM 调试可临时 `MODEL_GATEWAY_MODE=fake`（不要改 `.env.example` 默认值）。

---

## 开发指南

### 后端

详见 [backend/README.md](./backend/README.md) · [backend/AGENTS.md](./backend/AGENTS.md)

```bash
cd backend
uv sync
./start.sh
# DEBUGPY_LISTEN=5678 ./start.sh
uv run python scripts/export_openapi.py
```

### 前端

详见 [frontend/README.md](./frontend/README.md) · [frontend/AGENTS.md](./frontend/AGENTS.md)

```bash
cd frontend
yarn install --immutable
yarn dev
yarn lint && yarn typecheck && yarn test
```

### 可选：容器化 API（仍连宿主库）

```bash
# .env 中 DATABASE_URL / REDIS_URL 主机改为 host.docker.internal
DOCKER_BUILDKIT=0 docker compose up -d --build api
curl -sS http://127.0.0.1:3001/api/v2/health/ready
```

可选 Worker：`docker compose --profile worker up -d --build worker`。  
无 Compose `web` 服务；前端始终宿主 `yarn dev`。

### 本地回滚

```bash
docker compose stop api
docker compose -f docker-compose.yml -f docker-compose.deps.yml down
# 破坏性清库：加 -v
```

---

## 测试与质量

```bash
cd backend && uv sync && uv run pytest

python3 .codex/scripts/run_quality.py backend
python3 .codex/scripts/run_quality.py frontend
```

合并 / 发布加 `--force`。本地 Hook **不能替代** CI。  
CI 强制 `MODEL_GATEWAY_MODE=fake` + `PERSISTENCE_STRICT=false`。

---

## 可观测性

- API stdout：JSON 日志（`request_id` / `route` / `latency_ms`）
- 指标：`GET http://127.0.0.1:3001/metrics`
- OTel：默认关闭（`OTEL_ENABLED=false`）

详见 [T0.3 可观测性骨架](./docs/baseline/ops/T0.3-可观测性骨架.md)。

---

## 安全说明

- **不要**提交 `.env`、模型密钥、E2B Token 或生产凭据
- Cookie 会话变更须 CSRF；对象级越权对外表现为 404 / 未登录
- 沙箱默认强隔离；无 `E2B_API_KEY` 时返回不可用，不降级到本机裸跑
- 漏洞反馈：请通过 [GitHub Issues](https://github.com/Agile-Spark/learning-agent/issues) 私下联系维护者，或待补充的 `SECURITY.md` 渠道

更多见 [安全隐私与沙箱架构](./docs/baseline/architecture/03-安全隐私与沙箱架构.md)。

---

## 文档与路线

| 资源 | 链接 |
| --- | --- |
| 文档总览 | [docs/README.md](./docs/README.md) |
| 现行基线 | [docs/baseline/](./docs/baseline/) |
| 开放项 | [OPEN-ITEMS.md](./docs/baseline/architecture/OPEN-ITEMS.md) |
| 已发布快照 | [docs/releases/](./docs/releases/) |
| 进行中需求 | [docs/initiatives/](./docs/initiatives/) |
| OpenAPI | [`backend/openapi/openapi.yaml`](./backend/openapi/openapi.yaml) · 运行时 `/openapi.json` |
| 类生产 Compose 参考 | [`docker-compose.staging.example.yml`](./docker-compose.staging.example.yml) |

正式生产部署 **不在当前公开范围**；请以 `docs/releases/*/DELIVERY.md` 的已实现 / 未实现口径为准。

---

## 贡献

欢迎 Issue 与 Pull Request。提交前请：

1. Fork 本仓库并基于最新 `main` 开分支
2. 变更范围明确；不提交 `.env` 或密钥
3. 后端只用 **uv**，前端只用 **Yarn 4**（禁止 npm / pnpm / poetry 主流程）
4. 按影响跑 `run_quality.py`；改 API 时导出 OpenAPI
5. 新增产品行为按 `docs/` 与 `.codex/` 流程确认后再实现

研发角色与门禁：[AGENTS.md](./AGENTS.md) · [.codex/TEAM.md](./.codex/TEAM.md)

---

## 许可证

本仓库暂未附带开源许可证文件（GitHub License = TBD）。  
使用、分发或二次开发前请先与 [Agile-Spark](https://github.com/Agile-Spark) 维护者确认授权；确认后将补充 `LICENSE`。
