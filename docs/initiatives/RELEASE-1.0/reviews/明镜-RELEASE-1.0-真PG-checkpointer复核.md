# 明镜 · RELEASE-1.0 · 真 PG 对抗 · IMP-13／14 checkpointer 复核

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | 独立复跑真 PG sync／async checkpointer 冒烟；审 **R-IMP13-02** 有条件关闭口径 |
| 结论 | **同意 R-IMP13-02 有条件关闭**；**≠ FZ-05／UAT／演练／零 Memory 全绿** |

**硬句：** 本波＝独立测试库真 PG `PostgresSaver`＋`AsyncPostgresSaver` 冒烟 **PASSED（非 skip）**；生产零 Memory 端到端与 checkpoint **异库**冻检 **仍缺口，须保留条件**。

---

## 1. 环境探测

| 项 | 结果 |
| --- | --- |
| `pg_isready -h 127.0.0.1 -p 5432` | accepting connections |
| 库 | `learning_agent_test`（沿用 D-01） |
| 引擎 | PostgreSQL 18.6（Homebrew，aarch64） |
| 账户 | `postgres@127.0.0.1:5432`（无密码，与 D-01 一致） |
| DSN | `postgresql+psycopg://postgres@127.0.0.1:5432/learning_agent_test` |
| `LA_TEST_DATABASE_URL` | 同上 |
| `LANGGRAPH_DATABASE_URL` | **同值**（本波同库冒烟；schema 隔离见下） |

阻塞：无。

---

## 2. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `…::test_postgres_checkpointer_smoke_when_real_pg` + `…::test_async_postgres_checkpointer_smoke_when_real_pg -v` | **2 passed**（0.57s，**非 skip**） |
| 同 env 两文件全量 | **16 passed，0 skipped**（0.71s） |

冒烟断言摘要（代码）：

| 测 | schema | 覆盖 |
| --- | --- | --- |
| IMP-13 sync | `langgraph_runtime_test_imp13` | `setup` → `PostgresSaver` → `run_turn` → thread `usr_pg_imp13`／`run_pg_*` |
| IMP-14 async | `langgraph_runtime_test_imp14` | `AsyncPostgresSaver` → sync `run_turn` 拒 → `arun_turn` 成功 → `alist_thread_ids_for_user` |

未跑：全仓 Hook、Compose 零 Memory、FZ-05、UAT、双轨演练、SEC／YZ、checkpoint **异库**冻检联测。

---

## 3. R-IMP13-02 口径

| 债 | 本波判定 | 说明 |
| --- | --- | --- |
| **R-IMP13-02** | **有条件关闭** | 相对 IMP-13／14 抽检「真 PG skip」升级：本机真库 sync＋async 冒烟已绿。条件＝（1）本波 `LA_TEST`／`LANGGRAPH` **同库**，≠ 生产异库拓扑冻检；（2）生产「仅 PG、零 Memory」worker E2E 未验；（3）≠ FZ-05／UAT／演练。**禁止**扩读为全关或发布签字。 |

对照遗留：R-IMP13-01（Async 装配）已由 IMP-14 抽检关闭；本波不重开。

---

## 4. 明确未宣称

FZ-05 全表 · UAT／真实模型 · 双轨演练 · Compose／生产零 Memory 已验 · checkpoint 异库冻检联测 · 发布签字 · 全仓 Hook 本波复证 · 镇岳 P4-D1 正式签字

---

## 5. 下一步唯一动作

**北辰：问用户下一刀**——D 债／暂停收口／其他切片（勿默认宣称 checkpointer 债全清）。
