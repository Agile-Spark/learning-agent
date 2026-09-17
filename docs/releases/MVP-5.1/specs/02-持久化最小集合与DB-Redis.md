# 02 · 持久化最小集合与 DB / Redis 接线

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.1 |
| 状态 | 技术设计草案（**Q8 明细权威**） |
| 作者 | 穹顶 |
| 日期 | 2026-09-17 |
| 关联运维 | [云舟-本地Compose与CI差异](./云舟-本地Compose-PG-Redis与CI差异.md) |

---

## 1. 裁剪原则

1. **硬要求**：用户 → Postgres；会话 → Redis。
2. **主路径**：注册 → 登录 → 个人中心 → 画像 → 目标 → 诊断 → 计划 → 课堂关键回合。
3. **重启演示**：API 进程重启（及合理范围内 PG 保留数据）后，用户可再登录并继续目标/课堂，而非从零重建全部业务状态。
4. **不做一次全迁**：练习/沙箱 Job/项目/徽章/掌握投影等可延后，须在清单中显式标注。
5. **内容 fixture ≠ 持久化债**：诊断题库 / 课纲 catalog 文件源可继续作为确定性数据源。

---

## 2. 最小持久化集合表（权威）

### 2.1 In · Postgres（本版必须）

| 实体 / 表 | 对应现状 | 为何 In | 备注 |
| --- | --- | --- | --- |
| `user_account` | `UserStore` | 硬要求；注册登录 | 含 `password_hash` |
| `learner_profile` | `ProfileStore` | 角色门禁 + 画像 Chat；重启后勿丢角色 | JSON/列混合可接受 |
| `learning_goal` | `GoalStore` | 主路径中枢；状态机与计划确认 | 含澄清/诊断摘要/plan_json/course_version_id |
| `classroom_thread` | `ThreadStore` 线程元数据 | 进课堂与 phase | 含 `goal_id`、`current_node_id`、phase |
| `learning_event` | `ThreadStore` 事件 | 课堂回合可续；SSE 重放基础 | 按 `(thread_id, seq)` 唯一 |
| `idempotency_record` | Goal/Classroom 进程内 map | 写接口幂等跨重启 | 可先覆盖 goals + classroom turns；TTL 24h 可后台清 |

可选同批（**强烈建议一并做**，工期允许时）：

| 实体 | 说明 |
| --- | --- |
| `classroom_checkpoint` | LangGraph checkpoint 引用/blob；若本版不迁，重启后面堂图状态可能回退到「仅事件重放恢复」——实现须选一种恢复策略并文档化 |

**推荐默认**：checkpoint **本版迁 PG**（或至少持久化 `checkpoint_ref` + payload JSON），避免课堂重启后图状态丢失导致演示断裂。若工期紧张，可降级为「仅 event 重放 + 重建最小 checkpoint」，但须在实现任务中写明并让明镜验收。

### 2.2 In · Redis（本版必须）

| 键域 | 用途 |
| --- | --- |
| `la:session:*` | 会话权威（非业务权威数据） |
| （可选）登录限流计数 | 现有进程内限流可迁 Redis，便于多实例；单 API 本地可暂留内存，**不挡收口** |

### 2.3 延后 · 保持进程内 / 文件 / mock（本版 Out of 迁库）

| 实体 / Store | 理由 | 诚实边界 |
| --- | --- | --- |
| `CurriculumStore` / 课纲 YAML | 内容源已文件化 | 非用户权威状态 |
| 诊断 `bank_v0_mock` / plan catalog | 产品允许 fixture | ≠ LLM mock |
| `EvidenceStore` / `MasteryStore` 投影 | 主路径「可上课」不依赖掌握持久 | 重启后掌握 UI 可能空；**不得**对外宣称掌握已持久 |
| `PracticeStore` / `sandbox` Job | 沙箱保持 mock；练习非主路径阻断 | 重启丢练习记录 |
| `ProjectStore` / `BadgeStore` | 非主路径硬依赖 | 重启丢项目进度/徽章展示 |
| `InMemoryJobStore`（沙箱） | mock + inline worker | 保持 |
| 数据权利导出包 | 仍可为 process_local | 沿用 5.0 诚实边界 |
| pgvector / 情景记忆 | 无本版强制 | 不引入 |

### 2.4 一览（给北辰验收对照）

| 层级 | 集合 |
| --- | --- |
| **必须 In** | user_account, learner_profile, learning_goal, classroom_thread, learning_event, idempotency_record；Redis session |
| **建议同批 In** | classroom_checkpoint（或等价恢复策略） |
| **明确延后** | mastery/evidence, practice/job, project/badge, curriculum DB, 向量记忆, 导出对象权威化 |

---

## 3. DB 接线方案

### 3.1 技术选型

| 项 | 选型 |
| --- | --- |
| 驱动 | `postgresql+psycopg`（Compose 已预留 URL 形态） |
| ORM | **SQLAlchemy 2.x**（与 baseline 07 一致） |
| 迁移 | **Alembic**；首迁 `0001_mvp51_min_persistence` |
| 包管理 | `uv add` |

本仓 `adapters/db` 现为 stub；本版落地 engine/session factory、仓储实现、lifespan 初始化。

### 3.2 配置

| 变量 | 本地 Compose 默认 | 语义 |
| --- | --- | --- |
| `DATABASE_URL` | 指向 compose postgres | **必填**（`APP_ENV=local` / compose api） |
| `REDIS_URL` | 指向 compose redis | **必填**（同上） |
| `PERSISTENCE_STRICT` | 默认 `true` when local | 为 true 时禁止 Memory 会话回退、禁止跳过 DB ready |

测试：`APP_ENV=test` 可用 SQLite **或不**用；推荐 pytest 用 compose PG 或 testcontainers——若过重，允许 Memory User/Session **仅测试注入**，与运行时默认分离。

### 3.3 启动与 health

| 探针 | 本版语义 |
| --- | --- |
| `/health/live` | 不变：进程存活 |
| `/health/ready` | `database: ok|fail`（可连 + 迁移版本达标）；`redis: ok|fail`（可 PING）；**废除**长期 `database: skipped` 作为本地默认成功态 |

就绪失败：HTTP **503**，`status: not_ready`。本地文档要求开发者先看 ready 再测业务。

### 3.4 仓储替换策略

1. 定义 Port（可沿用/扩展现有 get_*_store 函数签名）。
2. PG Adapter 实现；`get_*_store` 在 lifespan 按配置选择。
3. 应用层尽量不改业务规则，只换存储。
4. 禁止在 API handler 直接写 SQL。

---

## 4. Redis 瞬时失败策略

| 场景 | 行为 |
| --- | --- |
| 启动时 `REDIS_URL` 缺失（strict） | **拒绝启动**或 ready=fail（二选一；推荐 fail-fast 启动日志 + ready fail） |
| 启动时 Redis 不可达 | ready `redis: fail`；**不**静默切 Memory |
| 运行中瞬时错误（get/set session） | 该请求 **401/503**（可区分）；**本请求**不得写入 Memory 冒充成功会话 |
| `APP_ENV=test` + 显式 Memory | 允许；仅测试 |

产品要求：「声称已接通」的本地默认不得静默永久回退内存——本策略满足。

---

## 5. 迁移与回滚

- 正向：Alembic upgrade。
- 回滚：downgrade 脚本或「仅向前兼容、保留表」说明；用户表含密码哈希，回滚需谨慎。
- 无生产数据迁移负担（本版无公开灰度）。

---

## 6. 验证

- Compose up → ready 中 database/redis 均为 ok。
- 注册用户 → 停 API → 起 API → 登录成功。
- 创建 goal + 进课堂写 turn → 停 API → 起 API → goal/thread/events 仍在。
- 单测：Memory/Fake 路径仍绿（CI）。
- 未要求：多实例会话粘滞压测、RLS、备份演练升级（沿用 5.0 脚本即可）。
