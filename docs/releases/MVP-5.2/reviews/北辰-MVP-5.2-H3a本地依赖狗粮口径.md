# 北辰 · MVP-5.2 · H3-a / 本地依赖狗粮口径

| 项目 | 内容 |
| --- | --- |
| 日期 | 2026-09-18 |
| 作者 | 北辰 |
| 来源 | 用户明确约束（实现有条件通过后补签 H3-a 前） |
| STATUS | `in_progress` · **未收口** |

---

## 1. 产品/验收口径（对 QD-1A 的澄清）

| 项 | 口径 |
| --- | --- |
| **QD-1A 不变** | H3-a **仅**「真实 Postgres 权威路径」算通过；**Memory 不算** |
| **依赖来源（新约束）** | Postgres、Redis **使用本机（或 `.env` 已指向的已有实例）**；配置以仓库根 **`.env`** 中 `DATABASE_URL` / `REDIS_URL`（及同类变量）为准 |
| **禁止** | 为狗粮 / H3-a 在 Docker Compose 里 **再单独起 `postgres` / `redis` 镜像容器** 充当依赖 |
| **Compose 若仍用** | 只跑需要容器化的服务（如 `api`），并令其连接 `.env` 指向的**宿主本地** PG/Redis；或以 **本地进程 + `.env`** 为主路径（不强制起库容器） |

> 一句话：**仍要真 PG（非 Memory）；库与 Redis 不进 Docker，跟 `.env`。**

---

## 2. H3-a 狗粮步骤（高层次 · 供明镜/云舟）

1. 确认本机 Postgres / Redis 已按 `.env` 可连；`GET /health/ready` → `database=ok`、`redis=ok`（非 skipped / Memory）。  
2. 启动 API：**优先**宿主 `uv run` + `.env`；若用 Compose，**不得** `up postgres redis` 作为本轮签字路径。  
3. 课堂对话若干 turns → 记录 thread / 节点·phase → **重启 API 进程**（及可选刷新前端）→ 重进同目标课堂：turns + 节点/phase 仍在。  
4. 明镜按此签字 H3-a；**禁止**用未设 `DATABASE_URL` 的 Memory 冒充。

---

## 3. 与仓库现状（云舟已落地 · 2026-09-18）

根目录 Compose **已对齐**本口径：

| 文件 | 行为 |
| --- | --- |
| [`docker-compose.yml`](../../../../docker-compose.yml) | 默认**无** `postgres`/`redis`；可选 `api` 读 `.env`，经 `host.docker.internal` 连宿主库 |
| [`docker-compose.deps.yml`](../../../../docker-compose.deps.yml) | **可选**一键起库 / Path B；**≠ H3-a 签字路径** |
| [`docker-compose.staging.example.yml`](../../../../docker-compose.staging.example.yml) | 类生产参考；非正式 prod |

提案落地：[云舟-MVP-5.2-Compose拆分与H3a对齐提案](../specs/云舟-MVP-5.2-Compose拆分与H3a对齐提案.md)。

**H3-a 仍禁止** `compose ... up postgres redis`（含 deps）作为本轮签字路径。

---

## 4. 受众

| 角色 | 动作 |
| --- | --- |
| 明镜 | 补签 H3-a 时按本文 §2，不以 Compose deps 内置 PG/Redis 为准 |
| 云舟 | **已落地**默认 compose 无库 + deps 可选 |
| 玄武 | 本地狗粮确保读 `.env` 的 DATABASE_URL/REDIS_URL |

---

## 5. Compose 本地 / 生产拆分（产品原则 · 2026-09-18）

| 项 | 北辰口径 |
| --- | --- |
| 原则 | **同意**：本地开发测试与后期生产配置隔离，避免本地 `.env`/库约定污染生产 |
| 与 H3-a | 本地剖面须落实「PG/Redis 跟 `.env`、不起库容器」；生产剖面另议，不共用硬编码 Compose DNS 冒充本地签字 |
| MVP-5.2 范围 | **纳入**：为补签 H3-a / 本地狗粮所需的**本地 compose 剖面（或等价 override）**；完整「生产级 compose 栈」若工期大 → **运维债 / 下轮**，不挡 5.2 有条件收口（须云舟评估） |
| 落地 | **用户已授权且云舟已落地（2026-09-18 · 选项②）**：本地默认无库 + deps 可选 + staging example；正式生产真部署仍不在本轮 |
| 提案 | [云舟-MVP-5.2-Compose拆分与H3a对齐提案](../specs/云舟-MVP-5.2-Compose拆分与H3a对齐提案.md) |
