# 明镜 · RELEASE-1.0 · 切片 IMP-14 · AsyncPostgresSaver 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-14：生产默认 `AsyncPostgresSaver` + `ainvoke`；关 R-IMP13-01；FZ Fake + IMP-13／14 回归；红线／遗留诚实 |
| 结论 | **有条件通过**；R-IMP13-01 可关；≠ FZ-05／UAT／双轨演练／真 PG 实测／worker 全量 async |

**硬句：** 本波＝有 DSN → AsyncSaver + `ainvoke`／粘滞 loop；**禁对 AsyncSaver sync invoke 假绿**；API 拒装／schema／冻检／P4-D1 serde **继承 IMP-13**；真 PG 无 env → skip；主循环仍 sync poll＝债。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/test_classroom_teach_graph_fz.py tests/test_classroom_checkpointer_imp13.py tests/test_classroom_checkpointer_imp14.py tests/test_classroom_agent_worker_imp4d.py -q` | **27 passed, 2 skipped**（0.79s） |
| skip 明细 | IMP-13 真 PG sync 冒烟；IMP-14 真 PG async 冒烟（均无 `LA_TEST_DATABASE_URL`／`LANGGRAPH_DATABASE_URL`） |
| `LA_TEST_DATABASE_URL`／`LANGGRAPH_DATABASE_URL` | **unset** → skip 诚实 |

未本波重跑全量 `backend-quality.sh`（灵枢自报 379p／34s；本波以 FZ + IMP-13／14 + worker 契约抽检为准）。

包版本：`langgraph==0.6.11`；`langgraph-checkpoint-postgres==3.0.5`；`langgraph-checkpoint==3.0.1`。

---

## 2. 红线抽检

| 红线 | 证据 | 判定 |
| --- | --- | --- |
| 生产有 DSN → Async + ainvoke | `resolve_worker_checkpointer_async` → `build_async_postgres_checkpointer`；`ClassroomTeachGraph.ainvoke`／`arun_turn`；facade `_invoke_teach_graph` 优先 `ainvoke` + `run_on_worker_loop` | **P** |
| 禁对 AsyncSaver sync invoke 假绿 | 图／Port 双闸：`graph.invoke`／`adapter.invoke` 遇 AsyncSaver → `RuntimeError`；`list_thread_ids_for_user` 拒 sync list；测 `test_invoke_refuses_when_marked_async_saver` + 真 PG smoke 内 refuse | **P** |
| API 拒装 | `refuse_api_process`；`entrypoints/api` **无** ckpt 装配；IMP-14 `test_refuse_api_still_blocks` | **P** |
| schema／冻检／serde 继承 | `langgraph_runtime`；`assert_checkpoint_writes_allowed`／`surface=checkpoint`；`JsonPlusSerializer(pickle_fallback=False, allowed_json_modules=())`；`test_freeze_blocks_arun_turn` | **P** |
| 初始化非请求建表 | setup 脚本默认 async；`run_setup=False` worker 默认；`--sync` 仅兼容 | **P** |

---

## 3. 装配与选型（诚实）

| 项 | 口径 | 判定 |
| --- | --- | --- |
| `AsyncPostgresSaver` + `AsyncConnectionPool` | `build_async_postgres_checkpointer`；有 DSN worker 默认 | **P（已装配；关 R-IMP13-01）** |
| 粘滞 loop | `async_runtime.run_on_worker_loop`；禁嵌套 running loop | **P（最小可证）** |
| sync `PostgresSaver` | 保留 compat／`--sync`／`resolve_worker_checkpointer_sync_compat`；**非**有 DSN 默认 | **P** |
| Fake／Memory | 无 DSN + local-like → Memory + warning；`arun_turn`／adapter `ainvoke` 绿 | **P** |
| staging/prod 无 DSN | 拒静默 Memory | **P（读码）** |

---

## 4. 遗留债（诚实）

| ID | 说明 | 严重度 |
| --- | --- | --- |
| R-IMP14-01 | worker **主循环仍 sync poll**（`__main__.run` while + `time.sleep`）；粘滞 loop 桥接 ≠ 全量 async | 中（架构／运维债） |
| R-IMP14-02 | 真 PG async／sync 冒烟本机 **未跑**（env unset → skip） | 信息 |
| R-IMP14-03 | FZ-05／UAT／云舟双轨演练 **未执行** | 信息 |
| R-IMP12-02 | 上游 `allowed_objects` deprecation warning（承接） | 低 |
| P4-D1 | 镇岳正式签字仍待（可选） | 信息 |

无本波阻断缺陷（测红／红线破 → 无）。R-IMP13-01（Async 未装配）→ **关闭**。

---

## 5. 明确未宣称

发布签字 · FZ-05 全表 · UAT／真实模型 · 双轨演练全绿 · 真 PG 冒烟本波实测 · worker 全量 async 化 · 全仓 Hook 本波复证 · 镇岳 P4-D1 正式签字

---

## 6. 下一步唯一动作

**北辰：问用户下一刀**——真 PG 冒烟／D 债（sync poll）／暂停收口，或其他切片。
