# 云舟 · MVP-5.2 · Compose 拆分与 H3-a 对齐提案

| 项目 | 内容 |
| --- | --- |
| 日期 | 2026-09-18 |
| 作者 | 云舟 |
| 状态 | **已落地（用户授权 · 选项②）** |
| 触发 | 用户问：是否拆成 2 个 compose（本地 vs 生产），避免本地配置污染生产 |
| 对齐 | [北辰-MVP-5.2-H3a本地依赖狗粮口径](../reviews/北辰-MVP-5.2-H3a本地依赖狗粮口径.md) |
| 落地文件 | 根 `docker-compose.yml` · `docker-compose.deps.yml` · `docker-compose.staging.example.yml` · `.env.example` · `.env.compose-path-b.example` · `README.md` |

---

## 1. 结论（先答用户）

| 问题 | 答复 |
| --- | --- |
| 拆成 2 个（或多文件）是否合理？ | **合理，且已落地**——隔离本地路径 / 可选一键起库 / 类生产参考；**不是**把生产正式部署绑死在 Compose。 |
| 生产是否应用 Compose？ | **否（当前阶段）**。`docker-compose.staging.example.yml` 仅作 **staging / 类生产参考**，禁止当作 prod 真理源。 |
| 本轮范围 | 用户拍板仅「②」：本地 compose 改造 + 可选 staging example；正式生产真部署不在本轮。 |

一句话：**本地 compose 跟 `.env` 宿主库；库容器仅可选 deps；生产不靠 compose。**

---

## 2. 已落地文件布局

| 文件 | 用途 | 默认 `up` 行为 |
| --- | --- | --- |
| `docker-compose.yml` | **本地默认**（H3-a / 日常） | **无** postgres/redis；可选 `api` + profile `worker`；URL 来自 `.env`（默认 host.docker.internal） |
| `docker-compose.deps.yml` | **可选一键起库**（≠ H3-a） | postgres + redis；merge 时覆盖 api 为 Compose DNS（Path B） |
| `docker-compose.staging.example.yml` | **类生产参考** | api + worker；强制外部 `DATABASE_URL`/`REDIS_URL`；无内嵌库 |

### 常用命令

```bash
# H3-a / 日常：宿主 API（推荐）——不起任何 compose 库
# uv run uvicorn ...（见根 README）

# 可选：容器 API 连宿主库（.env 用 host.docker.internal）
docker compose up -d --build api

# 可选 deps 起库（≠ H3-a）
docker compose -f docker-compose.yml -f docker-compose.deps.yml up -d postgres redis

# Path B（≠ H3-a）
DOCKER_BUILDKIT=0 docker compose -f docker-compose.yml -f docker-compose.deps.yml \
  --env-file /tmp/compose-path-b.env up -d --build postgres redis api
```

---

## 3. `.env` 分工（已同步 `.env.example`）

| 文件 | 职责 |
| --- | --- |
| `.env` | 本地唯一运行时配置（不提交） |
| `.env.example` | H3-a 主路径说明 + host.docker.internal 注释 |
| `.env.compose-path-b.example` | deps/Path B remap；≠ H3-a |
| staging example | 仅占位；密钥走 Secret Store |

---

## 4. 验证（落地回合）

- `docker compose config`（默认文件）可解析
- `docker compose -f docker-compose.yml -f docker-compose.deps.yml config` 可解析
- 默认 config **不含** postgres/redis 服务名

---

## 5. 回滚 / 风险 / 下一角色

| 项 | 内容 |
| --- | --- |
| 回滚 | `git revert` 上述 compose + README / `.env.example` |
| 风险 | 开发者仍习惯旧 Path A 命令；README 已改；明镜须按 H3-a §2 |
| 下一角色 | **明镜**按新口径跑 H3-a；**北辰**知晓 compose 冲突已消除 |

历史 MVP-5.1 W3「compose 起库为主路径」见 [ERRATA](../../../releases/MVP-5.1/ERRATA.md)。
