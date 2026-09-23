# 明镜 · RELEASE-1.0 · 切片 IMP-13 · checkpointer 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-13：生产同步 `PostgresSaver`／`langgraph_runtime` 接线；FZ Fake + 冻检／装配测；红线口径 |
| 结论 | **有条件通过**；关闭 R-IMP12-01 接线债可接受；≠ FZ-05／UAT／双轨演练／Async 全绿 |

**硬句：** 本波＝worker 可注入同步 Postgres checkpointer + Fake／冻检绿；**API 拒装**；**AsyncPostgresSaver 未装配**须记遗留；真 PG 冒烟本机无 `LA_TEST_DATABASE_URL` → skip。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/test_classroom_teach_graph_fz.py tests/test_classroom_checkpointer_imp13.py -q` | **14 passed, 1 skipped**（0.59s；skip＝真 PG） |
| `uv run pytest tests/test_classroom_agent_worker_imp4d.py tests/test_classroom_teach_graph_fz.py tests/test_classroom_checkpointer_imp13.py -q` | **21 passed, 1 skipped**（0.61s） |
| `LA_TEST_DATABASE_URL` | **unset** → `test_postgres_checkpointer_smoke_when_real_pg` skip（诚实） |

未本波重跑全量 `backend-quality.sh`（灵枢自报 373p／33s；本波以 FZ + IMP-13 + worker 契约抽检为准）。

包版本（`importlib.metadata`／`uv.lock`）：`langgraph==0.6.11`；`langgraph-checkpoint-postgres==3.0.5`；`langgraph-checkpoint==3.0.1`。

---

## 2. 红线抽检

| 红线 | 证据 | 判定 |
| --- | --- | --- |
| API 不持生产 checkpointer | `entrypoints/api`／`main.py` **无** Postgres 装配；`refuse_api_process` + `build_worker_teach_graph(service=api)` 测拒；仅 `agent_worker/teach_graph.py` 注入 | **P** |
| checkpoint ≠ 业务同事务 | 独立 `LANGGRAPH_DATABASE_URL`／schema `langgraph_runtime`；agents 无 Session／UoW；`run_setup=False` 默认；doc／`.env.example` 钉「非同事务」 | **P** |
| 冻后禁写 `surface=checkpoint` | `assert_checkpoint_writes_allowed` → `assert_user_writes_allowed(..., surface=checkpoint)`；图 `run_turn` 写前冻检；`test_freeze_blocks_checkpoint_write_path` + residue 夹具绿 | **P** |
| 初始化非请求建表 | `scripts/setup_langgraph_checkpointer.py` 一次性；`build_postgres_checkpointer(..., run_setup=False)` worker 默认；禁止热路径建表口径与测一致 | **P** |
| DSN／schema 独立 | `Settings.langgraph_database_url`／`langgraph_runtime_schema`；`search_path` 注入；prod 无 DSN 拒静默 Memory | **P** |

---

## 3. 装配与选型（诚实）

| 项 | 口径 | 判定 |
| --- | --- | --- |
| 同步 `PostgresSaver` + Pool | `checkpointer.build_postgres_checkpointer`；worker `resolve_worker_checkpointer` | **P（已接线）** |
| `AsyncPostgresSaver` | 代码仅文档提及；**无 import／装配** | **遗留（非阻断）** |
| Serde P4-D1 | `JsonPlusSerializer(pickle_fallback=False, allowed_json_modules=())` | **P（书面；≠镇岳签字）** |
| thread 命名 | `usr:<uid>:run:<rid>` | **P** |
| local/test 无 DSN | Memory + warning；staging/prod 拒启 | **P** |

---

## 4. 遗留债

| ID | 说明 | 严重度 |
| --- | --- | --- |
| R-IMP13-01 | **AsyncPostgresSaver 未装配**（sync invoke 栈；换 async 另刀） | 中（产品／架构债） |
| R-IMP13-02 | 真 PG 冒烟未跑（无 `LA_TEST_DATABASE_URL`） | 信息 |
| R-IMP13-03 | 云舟双轨 runbook／FZ-05／UAT **未执行** | 信息 |
| R-IMP12-02 | 上游 `allowed_objects` deprecation warning（承接） | 低 |
| P4-D1 | 镇岳正式签字仍待（可选抽检） | 信息 |

无本波阻断缺陷（测红／红线破 → 无）。

---

## 5. 明确未宣称

发布签字 · FZ-05 全表 · UAT／真实模型 · 双轨演练全绿 · AsyncPostgresSaver 生产就绪 · 真 PG 冒烟本波实测 · 全仓 Hook 本波复证 · 镇岳 P4-D1 正式签字

---

## 6. 下一步唯一动作

**北辰：问用户下一刀**——D 债／AsyncPostgresSaver／暂停收口，或其他切片。
