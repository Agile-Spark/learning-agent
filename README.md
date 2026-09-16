# LearningAgent

AI Learning Agent（个人中心 + 二级课堂）。研发角色与门禁见 [AGENTS.md](./AGENTS.md)、[docs/文档索引.md](./docs/文档索引.md)。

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
uv run uvicorn app.main:app --reload --port 8000

# 或镜像（backend 已就绪后）：
# docker compose up -d --build api
# 可选 Worker：docker compose --profile worker up -d --build worker
```

健康检查：`GET http://127.0.0.1:8000/api/v1/health/live` → `{ "status": "ok" }`。

### 3. 前端

```bash
cd frontend
corepack enable
yarn install --immutable
API_INTERNAL_URL=http://127.0.0.1:8000 yarn dev
```

浏览器访问默认 `http://127.0.0.1:3000`。前端 rewrite：`/api/backend/health/live` → 后端 `/api/v1/health/live`。

### 端口约定

| 服务 | 端口 |
| --- | --- |
| API | 8000 |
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
