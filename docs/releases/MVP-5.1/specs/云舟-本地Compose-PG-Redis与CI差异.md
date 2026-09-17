# 云舟 · MVP-5.1 本地 Compose 真实 PG/Redis 与 CI Fake 差异

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.3 |
| 文档状态 | **运维规格（过程件）**；T-OPS-1/2/3 已落地；**W3 Path B 冒烟已执行**（见 [云舟-MVP-5.1-W3-Compose冒烟runbook.md](./云舟-MVP-5.1-W3-Compose冒烟runbook.md)） |
| 作者 | 云舟（DevOps/SRE） |
| 日期 | 2026-09-17 |
| 产品权威 | [北辰-MVP-5.1 需求](../product/北辰-MVP-5.1-系统可运行与去Mock需求.md)（Q1/Q8/Q9 已决议） |
| 关联现状 | 根 `docker-compose.yml`、`.env.example`、`.github/workflows/ci.yml`、[baseline/ops/T0.3](../../../baseline/ops/T0.3-可观测性骨架.md)、[云舟-T9.1](../../../releases/MVP-5.0/specs/云舟-T9.1-发布CI备份回滚.md)、[云舟-T6.1](../../../releases/MVP-5.0/specs/云舟-T6.1-沙箱Job与Worker规格.md) |
| 范围 | 本地 + Compose 接通真实 Postgres / Redis；CI 可用 Fake；沙箱保持 mock；**不含** staging/prod 托管验收、公开灰度 |

---

## 1. 结论摘要

| 项 | 云舟决议（本版） |
| --- | --- |
| 「完整运行」主路径 | **本地 + Compose**：`postgres` + `redis` 为默认真实依赖；宿主或 Compose `api` 均须指向真实 URL |
| CI | **保持 Fake / 内存可绿**；不强制起真实 PG/Redis/LLM；门禁用显式 env 表达 |
| 沙箱 | **`SANDBOX_BACKEND=mock`**（沿用 T6.1）；文档诚实标注 ≠ 真隔离 |
| 禁止行为 | 在「声称已接通」的默认配置下，对 Redis **静默永久回退内存**；对 DB **永久 `skipped` 假绿**；对 LLM **静默 Fake 成功** |
| 本轮不交付 | staging/prod 集群、托管备份签字、CI 真实 LLM、沙箱切 E2B |

**一句话**：本地默认路径必须「Compose 起依赖 → env 指向真实 URL → ready 诚实 → 会话走 Redis、用户走 PG」；CI 与单测用**显式** Fake/Memory，不得冒充本地主路径。

---

## 2. 本地 Compose：默认真实依赖方案

### 2.1 服务与端口（沿用 T0.1，本版升为「权威本地依赖」）

| 服务 | 镜像（现状） | 宿主端口（默认） | 容器内 | 用途 |
| --- | --- | --- | --- | --- |
| `postgres` | `pgvector/pgvector:pg16` | `5432`（`POSTGRES_PORT`） | `5432` | 用户 + 穹顶最小集合权威存储 |
| `redis` | `redis:7-alpine` | `6379`（`REDIS_PORT`） | `6379` | 会话（本版硬要求）；限流/SSE 协调可同实例 |
| `api` | `backend/Dockerfile` runtime | `3001`（`API_PORT`） | `3001` | FastAPI；可选，开发者也可宿主 `uv run` |
| `worker` | 同镜像（`profiles: [worker]`） | — | — | 可选；沙箱仍 mock 时多数本地可不启 |

Compose 已对 `postgres` / `redis` 配置 `healthcheck`；`api` 的 `depends_on: condition: service_healthy` **保留**。

### 2.2 推荐拓扑（两种等价合法路径）

**路径 A（推荐 onboarding）— 仅依赖进容器，API/Web 跑宿主**

```text
Host:  uv run API :3001  +  yarn dev :3000
         │ DATABASE_URL / REDIS_URL → 127.0.0.1
Compose: postgres :5432 , redis :6379
```

**路径 B — API 也进 Compose（宿主 5432/6379/3001 冲突时优先）**

```text
Compose: postgres + redis + api
         api 内 DATABASE_URL → postgres:5432
         api 内 REDIS_URL    → redis:6379
Host:    yarn dev → API_INTERNAL_URL=http://127.0.0.1:<API_PORT>
```

两种路径均算「已接通」；无端口冲突时 README 以 **路径 A** 为最短命令。  
**若宿主已占用 5432/6379/3001**：`curl 127.0.0.1` 会打到宿主进程 — **优先 Path B**，并用 `POSTGRES_PORT`/`REDIS_PORT`/`API_PORT` remap（见 `.env.compose-path-b.example` 与 W3 runbook）。本仓库 **无 Compose `web` 服务**。

### 2.3 Env 样例（无真实密钥；与 `.env.example` 对齐并增量）

根目录 `.env`（自 `.env.example` 复制）**本地主路径必填**：

```bash
APP_ENV=local

# Postgres — 宿主连 Compose 映射端口
POSTGRES_USER=learning
POSTGRES_PASSWORD=learning
POSTGRES_DB=learning_agent
POSTGRES_PORT=5432
DATABASE_URL=postgresql+psycopg://learning:learning@127.0.0.1:5432/learning_agent

# Redis — 宿主连 Compose 映射端口
REDIS_PORT=6379
REDIS_URL=redis://127.0.0.1:6379/0

# 持久化严格模式（与穹顶 02 对齐）：禁止静默 Memory / 假绿 skipped
PERSISTENCE_STRICT=true

API_PORT=3001
API_INTERNAL_URL=http://127.0.0.1:3001

# 沙箱 — 本轮保持 mock（诚实）
SANDBOX_BACKEND=mock

# LLM — 与灵枢 03 对齐：MODEL_GATEWAY_MODE；本地默认 live，缺密钥失败可诊断
# MODEL_GATEWAY_MODE=live
# MODEL_PROVIDER=openai_compatible
# MODEL_BASE_URL=https://api.example.com/v1
# MODEL_API_KEY=          # 仅本地填写
# MODEL_NAME=...
```

Compose 服务 `api` / `worker` 内默认（已存在，保持）：

```text
DATABASE_URL=postgresql+psycopg://learning:learning@postgres:5432/learning_agent
REDIS_URL=redis://redis:6379/0
APP_ENV=local
```

**禁止**：把生产 LLM Key、E2B Key、OIDC secret 写入仓库或 Compose 明文提交。

### 2.4 Ready / Live 探针诚实性要求

| 探针 | 语义 | MVP-5.1 要求 |
| --- | --- | --- |
| `GET /api/v1/health/live` | 进程存活 | 保持轻量；**不**因 DB/Redis 失败而失败；Compose `api` 容器 healthcheck 可继续用 live（进程起得来） |
| `GET /api/v1/health/ready` | 依赖就绪 | **废除**「`DATABASE_URL` 已配置仍 `database: skipped`」的假绿 |

**Ready 契约（运维约束；字段名交穹顶写入 OpenAPI）**：

| `checks` 键 | 当对应 URL **已配置** | 当 URL **未配置** |
| --- | --- | --- |
| `database` | 实测连通（如 `SELECT 1`）→ `ok` / `fail` | 仅允许在 **显式测试/CI 模式** 下为 `skipped`；本地主路径文档 **禁止** 未配置 |
| `redis` | PING → `ok` / `fail` | 同上；本地主路径禁止未配置还宣称完整运行 |
| `config` | 配置加载成功 → `ok` | — |
| `session_backend`（推荐） | `redis` \| `memory`；与真实运行时一致 | 便于验收「非内存默认」 |
| `sandbox`（推荐） | `mock`（本轮固定） | 诚实标注 |

**HTTP 状态**：

- 所需依赖任一 `fail` → **`503`**，`status` ≠ `ok`（建议 `not_ready`）。
- 全部必检通过 → **`200`**，`status: ok`。

**验收口令（产品 §6.1）**：

```bash
docker compose up -d postgres redis
# 配置 DATABASE_URL / REDIS_URL 后启动 API
curl -sS -o /tmp/ready.json -w "%{http_code}\n" http://127.0.0.1:3001/api/v1/health/ready
# 期望：200；JSON 中 database=ok、redis=ok；不得再出现 database=skipped（主路径）
```

停掉 Redis 后再打 ready → 期望 **503** 且 `redis=fail`（不得仍 200 + 静默 memory）。

### 2.5 Compose 层依赖健康（已有，保持）

- Postgres：`pg_isready -U … -d …`
- Redis：`redis-cli ping`
- `api` 仅在 `postgres`/`redis` healthy 后启动（路径 B）

说明：Compose health **不能替代** 应用 ready；两者都要诚实。

---

## 3. 失败策略：禁止「声称已接通」下静默永久回退内存

### 3.1 现状问题（须改）

`init_session_store`：设了 `REDIS_URL` 但连接失败时 **warning 后永久切 `MemorySessionStore`**，进程继续「看似正常」。这与产品「本地默认真实 Redis、不得静默永久回退」冲突。

DB health 永久 `skipped` 同属假绿，须一并消除（主路径）。

### 3.2 推荐行为矩阵

| 场景 | 推荐行为 | 禁止 |
| --- | --- | --- |
| **本地主路径**（`APP_ENV=local` 且文档声称完整运行；`REDIS_URL` / `DATABASE_URL` 已设） | **启动期 fail-fast** 或启动后 ready=503 且**拒绝创建会话 / 拒绝需 DB 的写路径**；日志明确 `redis_required` / `database_required` | 静默改用内存会话并继续 200 业务 |
| **瞬时故障**（启动曾成功，运行中 Redis 短暂不可达） | 请求级重试（短、有上限）→ 失败返回 **503** + 稳定 `error.code`（如 `REDIS_UNAVAILABLE` / `DEPENDENCY_UNAVAILABLE`，代号交穹顶）；**进程不得**把 `_store_backend` 永久改成 `memory` | 一次失败后整进程降级内存直至重启 |
| **显式测试 / CI** | `APP_ENV=test` + `PERSISTENCE_STRICT=false` + `MODEL_GATEWAY_MODE=fake`；可未设 `REDIS_URL`（Memory）且文档标明「非完整运行」 | 在 README「完整运行」章节引导 unset REDIS |
| **开发者临时无依赖调试** | 显式 `PERSISTENCE_STRICT=false` 且未设 `REDIS_URL` + 日志 **ERROR/WARNING 醒目**；不得作为默认 `.env.example` | 默认 `.env.example` 省略 Redis 却写「已接通」 |
| **LLM 未配置**（本地） | 画像 Chat / 课堂回合 **失败可诊断**（非 200 Fake 稿） | 静默 Fake 成功 |
| **沙箱** | 保持 mock；错误/说明文案标明 mock | 验收宣称真隔离 |

### 3.3 配置开关建议（命名交穹顶/玄武落地，云舟运维约束）

| 变量（与穹顶 02 / 灵枢 03 对齐） | 本地默认 | CI/单测 | 含义 |
| --- | --- | --- | --- |
| `DATABASE_URL` | 必填（主路径） | 可空 + 测试夹具/Fake 仓库 | PG |
| `REDIS_URL` | 必填（主路径） | 可空 + Memory | 会话 |
| `PERSISTENCE_STRICT` | `true`（local） | `false` | true：禁止 Memory 会话回退、禁止跳过 DB ready |
| `MODEL_GATEWAY_MODE` | `live` | `fake` | 见灵枢 03（勿用 `real`）；local 未配密钥 → 失败非 Fake |
| `SANDBOX_BACKEND` | `mock` | `mock` | 本轮不变 |

瞬时失败策略的**代码细节**交穹顶 `02`；本规格钉死：**不得永久静默回退**。

---

## 4. CI 与本地差异：何时 Fake、门禁如何表达

### 4.1 环境对照

| 维度 | 本地完整运行 | CI（GitHub Actions 现状 + 本版） |
| --- | --- | --- |
| Postgres | Compose 真实 | **不强制**起服务；单测/契约用进程内或 Fake 仓库 |
| Redis | Compose 真实 | **不强制**；unset `REDIS_URL` + `PERSISTENCE_STRICT=false` |
| LLM（画像+课堂） | **真实**（env 密钥） | **`MODEL_GATEWAY_MODE=fake` 强制** |
| Judge | 可不真 | Fake / 既有路径 |
| 沙箱 | mock | mock |
| 目标 | 主路径可演示、重启不丢用户 | 门禁可绿、无外网付费 LLM、无密钥 |

### 4.2 门禁如何表达（推荐改动点）

在 `.github/workflows/ci.yml` 的 `backend` job 增加**显式** env（名称以落地为准，注释必须写清「CI Fake，非本地主路径」）：

```yaml
# backend job（示意）
env:
  APP_ENV: test
  # CI：显式 Fake / 非严格持久化 — 禁止依赖外网 LLM 与 Compose 依赖
  MODEL_GATEWAY_MODE: fake
  PERSISTENCE_STRICT: "false"
  SANDBOX_BACKEND: mock
  # 故意不设 DATABASE_URL / REDIS_URL（单测 Memory）；与本地主路径分离
```

门禁矩阵（延续 T9.1，本版增量只在「语义诚实」）：

| Job | 必过 | 与 Fake 关系 |
| --- | --- | --- |
| `lockfiles` | uv.lock + yarn.lock | 无关 |
| `frontend` | `yarn install --immutable` → lint → typecheck → test → build | 前端单测不调真实 LLM |
| `backend` | `uv sync --frozen` → ruff → mypy → pytest → contract | **必须**在 Fake/Memory 下绿；缺锁/缺契约仍失败即红 |
| `backend-image` | `docker build` 无 push | 不在 build 阶段连真实 PG/Redis |

**禁止**：

- CI 因「没起 Postgres」而跳过契约 job；
- CI 默认走 real LLM 导致偶发红或产生费用；
- 用「CI 也 Fake」作为本地默认配置的借口。

### 4.3 本地质量 Hook 与 CI 关系

- 本地：`.cursor/hooks/backend-quality.sh` / `frontend-quality.sh`（**不能替代** CI）。
- 开发者本机跑「完整运行」验收时，**额外**执行 §2.4 ready 与注册登录冒烟；Hook 本身可不依赖真实 LLM。

### 4.4 可选后续（非本版阻断）

- CI service container 起 Postgres/Redis 跑一小撮「接线冒烟」job：有利于防回归，**非**收口阻断（对齐产品「CI Fake 即可」）。
- 镜像漏洞扫描：仍待与镇岳对齐（T9.1 遗留）。

---

## 5. 开发者 Onboarding 最小命令清单

包管理器硬约束：**前端 Yarn ≥4**；**后端 uv**。禁止 npm/pnpm/bun / pip 主流程。

```bash
# 0) 前置：Docker、Node 22+、corepack、uv
corepack enable

# 1) 环境（无真实生产密钥）
cp .env.example .env
# 编辑 .env：保留 DATABASE_URL / REDIS_URL；填入本地 MODEL_*（完整课堂/画像路径需要）

# 2) 真实依赖
docker compose up -d postgres redis
docker compose ps   # postgres/redis healthy

# 3) 后端
cd backend
uv sync
# 迁移命令以穹顶/玄武落地为准，例如：
# uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 3001
# 另终：
curl -sS http://127.0.0.1:3001/api/v1/health/live
curl -sS http://127.0.0.1:3001/api/v1/health/ready   # 期望 database=ok redis=ok

# 4) 前端
cd frontend
yarn install --immutable
API_INTERNAL_URL=http://127.0.0.1:3001 yarn dev
# 浏览器 http://127.0.0.1:3000 → 注册/登录主路径（非仅 dev/login）

# 5) 质量（可选，提交前）
bash .cursor/hooks/backend-quality.sh
bash .cursor/hooks/frontend-quality.sh
```

**沙箱说明（须写进 README 诚实段）**：`SANDBOX_BACKEND=mock` — 练习跑题为 mock，**不是** E2B 真隔离。

**仅跑单测（非完整运行）**：

```bash
cd backend && uv sync && uv run pytest
# 允许 Memory / Fake；不要把该路径写成「系统已接通」
```

---

## 6. 风险与回滚注意

### 6.1 风险

| ID | 风险 | 影响 | 缓解 |
| --- | --- | --- | --- |
| OPS-51-01 | 开发者未起 Compose 却沿用旧「内存回退」习惯 | 以为已接通，重启丢会话/用户 | fail-fast + ready 503；README 改默认路径 |
| OPS-51-02 | `docker compose down -v` 误删卷 | 本地注册用户全丢 | 文档醒目警告；备份演练脚本仍可用 `scripts/pg-backup-restore-drill.sh` |
| OPS-51-03 | 宿主端口 5432/6379/**3001** 冲突 | 连错实例或测错 API（ready 假 fail） | **优先 Path B**；`POSTGRES_PORT`/`REDIS_PORT`/`API_PORT` remap；见 W3 runbook |
| OPS-51-04 | 真实 LLM 费用/不稳定 | 本地体验差 | 密钥可选；未配失败明确；CI Fake |
| OPS-51-05 | CI 与本地配置漂移 | 「我这边绿、CI 红」或反向 | workflow 显式 `MODEL_GATEWAY_MODE=fake`；文档对照表 §4.1 |
| OPS-51-06 | 沙箱 mock 被误宣传 | 安全口径风险 | README / 验收清单固定「本轮 mock」 |
| OPS-51-07 | 迁移不可逆 | 无法靠 down 回滚 | 仅向前兼容；紧急回退应用版本读旧列（沿用 04 / T9.1） |

### 6.2 回滚路径（本地）

| 变更 | 回滚 |
| --- | --- |
| Compose 依赖 | `docker compose stop postgres redis` 或 `docker compose down`（**不加 `-v`** 可保留数据） |
| 清空本地 DB | `docker compose down -v` — **破坏性**，仅开发者明确需要时 |
| API/前端代码 | git 回退提交；重新 `uv sync` / `yarn install --immutable` |
| 会话策略实验 | 恢复 `REDIS_URL` + `PERSISTENCE_STRICT=true`；重启 API |
| 事故止损（本地） | `SANDBOX_NEW_JOBS_ENABLED=false`；LLM 可临时显式 `MODEL_GATEWAY_MODE=fake`（**仅调试**，不得改 `.env.example` 默认） |
| 观测噪音 | `METRICS_ENABLED=false` / `OTEL_ENABLED=false`（T0.3） |

**本版不承诺**：托管平台一键回滚、生产 Secret 轮换演练（沿用 T9.1 边界）。

### 6.3 监控告警（本地最低关注）

| 优先级 | 信号 | 本阶段数据源 |
| --- | --- | --- |
| P1（本地） | ready 变 503；PG/Redis 不可达 | `health/ready` + API JSON 日志 |
| P1 | API 5xx 升高 | `/metrics` `http_responses_5xx_total` |
| P2 | 模型调用失败率（配了真实 LLM 时） | 日志 `error_code`（如 `UPSTREAM_MODEL_ERROR`） |
| — | 生产 pager | **无**（本版不做） |

日志仍禁止：密钥、Cookie、完整 Prompt、思维链（T0.3 §6）。

---

## 7. 环境 / 发布变更清单（T-OPS-1/2/3 落地）

| 变更面 | 内容 | 状态 |
| --- | --- | --- |
| `docker-compose.yml` | Path B 容器内 DB/Redis 固定 Compose DNS；补 `PERSISTENCE_STRICT` / `MODEL_GATEWAY_MODE` / `SANDBOX_BACKEND`；注释禁止静默 memory | **已落地** |
| `.env.example` | 主路径必填 DB/Redis；`PERSISTENCE_STRICT`；`MODEL_GATEWAY_MODE=live` + LLM 占位；沙箱 mock 诚实 | **已落地** |
| `.github/workflows/ci.yml` | backend job 显式 `APP_ENV=test` / `MODEL_GATEWAY_MODE=fake` / `PERSISTENCE_STRICT=false` / `SANDBOX_BACKEND=mock` | **已落地** |
| 根 `README.md` + `backend/README.md` | onboarding 路径 A；ready 诚实口径；沙箱 mock | **已落地** |
| `backend` health/session | ready 实测；废除主路径 `skipped`；去掉 Redis 静默永久 memory | **应用侧已具备**（W3 冒烟验证 ready 诚实） |
| W3 Path B 冒烟 | ready + register→重启→login；端口冲突 runbook | **已落地**（2026-09-17） |
| `docs/baseline/ops/` | 收口后再回写短文 | 待 initiative 收口 |
---

## 8. 与兄弟规格的边界

| 角色 | 分工 |
| --- | --- |
| **穹顶 `02`** | 持久化最小集合、瞬时失败错误码、OpenAPI ready 字段终稿 |
| **灵枢 `03`** | `MODEL_GATEWAY_MODE`、画像/课堂切真、Judge 延后、未配置失败语义 |
| **镇岳** | 密码/会话安全；不因本地 Cookie 会话宣称生产 IdP |
| **明镜** | 用例覆盖 ready 诚实、CI Fake 绿、沙箱 mock 不误验 |
| **玄武 / 织梦** | `in_progress` 后实现 |
| **云舟（本文）** | Compose/env/CI 差异、失败策略运维约束、onboarding、回滚与风险 |

---

## 9. 交接结论

### 完成内容

- **T-OPS-1**：`.env.example` 补齐 `DATABASE_URL` / `REDIS_URL` / `PERSISTENCE_STRICT` / `MODEL_GATEWAY_MODE=live` 与 LLM 占位；根 README + backend README 本地步骤（路径 A）。
- **T-OPS-2**：Compose `api`/`worker` 内 DB/Redis 固定 Compose DNS（避免宿主 `127.0.0.1` 误注入）；透传 `PERSISTENCE_STRICT` / `MODEL_GATEWAY_MODE` / `SANDBOX_BACKEND`；live healthcheck 与 ready 语义注释对齐。
- **T-OPS-3**：CI backend job 显式 Fake / 非严格持久化 env。

### 变更文件

- `.env.example`、`docker-compose.yml`、`.github/workflows/ci.yml`、`README.md`、`backend/README.md`
- `docs/initiatives/MVP-5.1/specs/云舟-本地Compose-PG-Redis与CI差异.md`（本文件状态回写）

### 验证命令与结果

- `docker compose config`：配置可解析
- 对照 grep：CI 含 `MODEL_GATEWAY_MODE=fake`；`.env.example` 含 `PERSISTENCE_STRICT`
- **W3 Path B 冒烟（2026-09-17）**：remap `15432/16379/13001` 后 `health/ready` → `database=ok`/`redis=ok`；register→`restart api`→login **200**（详见 W3 runbook）

### 未执行检查

- CI 流水线实跑、真 LLM 狗粮、浏览器 E2E、Compose `web`（仓库无该服务）
- 镜像正式多架构（Apple Silicon 上 amd64+qemu 可用但慢）

### 遗留风险

- 见 §6.1；Docker Hub 不稳时需 `DOCKER_BUILDKIT=0` 或本地 base 镜像。

### 下一角色与下一步动作

1. **明镜**：按 [云舟-MVP-5.1-W3-Compose冒烟runbook.md](./云舟-MVP-5.1-W3-Compose冒烟runbook.md) 复测。
2. **玄武**：会话/ready 回归配合；可选启动期迁移体验。
3. **北辰**：UAT 优先 Path B 或 remap 后 Path A。

---

## 10. 变更记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| 0.1 | 2026-09-17 | 初稿：Compose 真实依赖、失败策略、CI Fake、onboarding、风险回滚 |
| 0.2 | 2026-09-17 | T-OPS-1/2/3 落地；`MODEL_GATEWAY_MODE` 对齐灵枢 `live`；Path B DNS 修正 |
| 0.3 | 2026-09-17 | W3 冒烟通过；宿主端口冲突优先 Path B + remap；链到 W3 runbook |
