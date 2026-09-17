# 云舟 · MVP-5.1 W3 Compose 冒烟 Runbook

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 1.1 |
| 日期 | 2026-09-17 |
| 角色 | 云舟 |
| 结论 | **Path B 冒烟通过**（ready 真 PG/Redis；register → **重启 api** → login/me） |
| 沙箱 | `SANDBOX_BACKEND=mock`（本轮保持） |
| CI | 仍 Fake（未改坏） |
| 密钥 | 未提交；本 runbook 无真实密钥 |
| Compose web | **仓库无 `web` 服务**；前端仍宿主 `yarn dev` |
| 关联 | [云舟-本地Compose-PG-Redis与CI差异.md](./云舟-本地Compose-PG-Redis与CI差异.md)、[`.env.compose-path-b.example`](../../../../.env.compose-path-b.example) |

---

## 1. 本次实测结果（摘要）

| 检查项 | 结果 |
| --- | --- |
| Path B：`postgres` + `redis` + `api` | **通过**（宿主端口 remap `15432/16379/13001`） |
| `GET /api/v1/health/ready` | HTTP **200**；`database=ok`、`redis=ok`；`session_backend=redis`；`sandbox=mock`（**非** skipped） |
| register → **重启 api** → login / me | **通过**（用户落 PG） |
| Path B `--build` | Hub `auth.docker.io` 曾超时；本地已有 `python:3.12-slim` 时用 **`DOCKER_BUILDKIT=0`** 构建成功 |
| 沙箱 / CI | Compose 内 `SANDBOX_BACKEND=mock`；CI 仍 `MODEL_GATEWAY_MODE=fake` |

**可交明镜复测**（对照下文命令）。复测前务必 `docker compose ps` 看**实际宿主机端口**。

---

## 2. 宿主端口冲突：优先 Path B + remap

### 2.1 现象（本机实测）

| 端口 | 宿主 | Compose | 风险 |
| --- | --- | --- | --- |
| `5432` | 本机 Postgres 听 `127.0.0.1` | `0.0.0.0:5432` | Path A 的 `DATABASE_URL=...@127.0.0.1:5432` **打到宿主库**（`role "learning" does not exist`） |
| `6379` | 本机 Redis 听 `127.0.0.1` | `0.0.0.0:6379` | Path A 可能连错 Redis |
| `3001` | 宿主 `uvicorn` 听 `127.0.0.1` | `*:3001` | `curl 127.0.0.1:3001` **打到宿主 API**（Compose ready 像 `database=fail`） |

```bash
lsof -nP -iTCP:5432 -sTCP:LISTEN
lsof -nP -iTCP:6379 -sTCP:LISTEN
lsof -nP -iTCP:3001 -sTCP:LISTEN
```

### 2.2 推荐

| 优先级 | 做法 |
| --- | --- |
| **首选** | **Path B**（api 走 Compose DNS，不受宿主 `127.0.0.1` 抢端口影响）+ 必要时 remap 发布端口 |
| 次选 | Path A + `POSTGRES_PORT`/`REDIS_PORT` remap，并同步改 `.env` URL |
| 临时 | 停宿主占用进程（须开发者明确同意） |

样例：复制 [`.env.compose-path-b.example`](../../../../.env.compose-path-b.example) → `/tmp/compose-path-b.env`（默认 `15432/16379/13001`）。

---

## 3. Path B（可复现，优先）

```bash
# 仓库根 — 避免宿主 POSTGRES_USER=postgres 污染首次卷初始化
export POSTGRES_USER=learning POSTGRES_PASSWORD=learning POSTGRES_DB=learning_agent

cp .env.compose-path-b.example /tmp/compose-path-b.env
# Hub metadata 不稳但本地已有 python:3.12-slim 时：
DOCKER_BUILDKIT=0 docker compose --env-file /tmp/compose-path-b.env up -d --build postgres redis api
docker compose --env-file /tmp/compose-path-b.env ps
# 记下 API 宿主机端口（例 13001），下称 $API_PORT

# 迁移（镜像已含 alembic；旧镜像见 §3.1 挂载备选）
docker compose --env-file /tmp/compose-path-b.env exec api alembic upgrade head

curl -sS -w "\nHTTP:%{http_code}\n" "http://127.0.0.1:${API_PORT:-13001}/api/v1/health/ready"
# 期望：200；database=ok redis=ok；不得 skipped

# 可选持久化：register → 重启 api → login
EMAIL="smoke_$(date +%s)@example.com"
PASS='SmokeTest1!'
curl -sS -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASS\",\"display_name\":\"W3 Smoke\"}" \
  "http://127.0.0.1:${API_PORT:-13001}/api/v1/auth/register"
# 期望：201

docker compose --env-file /tmp/compose-path-b.env restart api
until curl -sf "http://127.0.0.1:${API_PORT:-13001}/api/v1/health/ready" | grep -q '"status":"ok"'; do sleep 2; done

curl -sS -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASS\"}" \
  "http://127.0.0.1:${API_PORT:-13001}/api/v1/auth/login"
# 期望：200
```

容器内 `DATABASE_URL` / `REDIS_URL` 硬编码 Compose DNS，**不**继承宿主 `.env` 的 `127.0.0.1`。

### 3.1 已知坑与解除

| 阻塞 | 解除 |
| --- | --- |
| Docker Hub 超时 / auth 拒绝 | 本地 base 镜像 + `DOCKER_BUILDKIT=0`；或仅 `up -d api`（已有 `learningagent-api`） |
| 宿主占 3001 | remap `API_PORT` 或停宿主 uvicorn；**勿盲 curl 3001** |
| `POSTGRES_USER=postgres` 污染卷 | `down` 后删项目 pgdata 卷，用 `POSTGRES_USER=learning` 重建 |
| amd64 镜像跑 arm64 | qemu 慢、首启多等十几秒；长期补多架构（非阻断） |
| 旧镜像无 alembic | 挂载 one-off： |

```bash
NET=$(docker inspect learningagent-postgres --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}')
docker run --rm --network "$NET" \
  -e DATABASE_URL=postgresql+psycopg://learning:learning@postgres:5432/learning_agent \
  -v "$PWD/backend/alembic:/app/alembic:ro" \
  -v "$PWD/backend/alembic.ini:/app/alembic.ini:ro" \
  --entrypoint "" learningagent-api \
  bash -c 'cd /app && alembic upgrade head'
```

---

## 4. Path A（Hub / 构建失败时的替代）

目标：宿主 API + Compose 真 PG/Redis；ready 仍须 `database=ok` / `redis=ok`。

```bash
export POSTGRES_USER=learning POSTGRES_PASSWORD=learning POSTGRES_DB=learning_agent
# 宿主已占 5432：必须 remap，例如 POSTGRES_PORT=15432（并同步 DATABASE_URL）
docker compose up -d postgres redis

cd backend
export DATABASE_URL="postgresql+psycopg://learning:learning@127.0.0.1:${POSTGRES_PORT:-15432}/learning_agent"
export REDIS_URL="redis://127.0.0.1:${REDIS_PORT:-16379}/0"
export PERSISTENCE_STRICT=true APP_ENV=local MODEL_GATEWAY_MODE=fake
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 13001
# ready / register / login 同上（注意端口）
```

Path A 坑：`127.0.0.1:5432` 在双监听时打到**宿主库**；`alembic` 需显式 `DATABASE_URL`（不会自动读根 `.env`）。

---

## 5. 回滚 / 清理

```bash
docker compose --env-file /tmp/compose-path-b.env stop api
docker compose --env-file /tmp/compose-path-b.env down          # 保留卷
# docker compose --env-file /tmp/compose-path-b.env down -v    # 破坏性清库
```

---

## 6. 监控 / 告警（本地）

- 存活：`GET /api/v1/health/live`
- 依赖：`GET /api/v1/health/ready`（禁止主路径 `skipped` 假绿）
- 指标：`GET /metrics`
- 本轮无云端 pager；失败看 `docker logs learningagent-api`

---

## 7. 与 CI / 沙箱边界

| 环境 | PG/Redis | LLM | 沙箱 |
| --- | --- | --- | --- |
| 本 runbook | Compose 真实 | 冒烟可用 `fake` | **mock** |
| CI | Memory | **fake** | mock |

---

## 8. 交接

### 完成内容

- Path B 冒烟执行并固化；宿主 5432/6379/3001 冲突推荐 **Path B + remap**
- ready 诚实 + 注册持久化通过；沙箱 mock、CI Fake 未改坏

### 变更文件

- 本文件；根 `README.md`；`.env.compose-path-b.example`；`云舟-本地Compose-PG-Redis与CI差异.md`；`STATUS.md`；`docker-compose.yml` 注释；`backend/Dockerfile`（打入 alembic）

### 验证

- 本机 2026-09-17：ready 200（`database`/`redis`=ok）；register→restart→login/me 200

### 未执行

- Compose web（无服务）、真 LLM 狗粮、浏览器 E2E、CI 实跑、镜像多架构正式化

### 遗留风险

| 风险 | 建议 |
| --- | --- |
| Docker Hub 不稳 | `DOCKER_BUILDKIT=0` / 缓存镜像 / Path A |
| 端口与 `POSTGRES_USER` 污染 | 以 `docker compose ps` + 显式 `learning` 为准 |
| amd64@arm64 qemu | 可复测；必要时本机构建 arm64 |

### 下一角色

1. **明镜**：按本 runbook 复测 ready + register→重启→login  
2. **玄武**：可选启动迁移体验  
3. **北辰**：UAT 优先 Path B 或 remap Path A  

---

## 变更记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| 1.0 | 2026-09-17 | 初稿：Path B 通过 + Path A 替代 |
| 1.1 | 2026-09-17 | 固化端口冲突 remap；register→重启 api→login；`DOCKER_BUILDKIT=0`；镜像内 alembic |
