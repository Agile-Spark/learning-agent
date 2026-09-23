# 明镜 · RELEASE-1.0 · 切片 LangGraph · IMP-12 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-12：官方 `langgraph` 替换 Classroom 等价 runner；FZ Fake 子集复跑 + 入口兼容 + 红线口径 |
| 结论 | **有条件通过**；≠ 发布签字、≠ FZ-05／生产 PostgresSaver／UAT 全绿 |

**硬句：** 本波＝官方 `StateGraph` + Fake／MemorySaver 绿；**生产 checkpointer 未接线 → 禁止宣称 checkpoint／FZ-05 绿**。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/test_classroom_teach_graph_fz.py -q` | **6 passed**（0.39s；1× JsonPlusSerializer deprecation warning） |
| `cd backend && uv run pytest tests/test_classroom_agent_worker_imp4d.py tests/test_classroom_teach_graph_fz.py -q` | **13 passed**（0.65s；入口兼容旁证） |

未重跑全量 `backend-quality.sh`（灵枢自报 365 passed／32 skipped；本波以 FZ + worker 契约抽检为准）。

---

## 2. 入口兼容（读码 + 测）

| 项 | 证据 | 判定 |
| --- | --- | --- |
| `run_turn` | `ClassroomTeachGraph.run_turn` 仍从 `fixed_input` 装配 State；缺 `task_semantics` 拒入（FZ 测） | **P** |
| `TeachGraphPort` | `ports/teach_graph.py` 契约未改；`SkeletonTeachGraphAdapter.invoke` → `run_turn` → `TeachGraphResult` | **P** |
| Worker／drain | `classroom_drain` 仍经 Port；`test_default_adapter_invokes_lingshu_graph` + IMP-4d journal／fencing 测绿 | **P** |
| 图实现 | `graph.py` 拓扑 policy→…→commit；`StateGraph.compile().invoke`；旧名 `ClassroomAgentSkeleton` 别名保留 | **P** |

---

## 3. 红线口径（诚实）

| 红线 | 证据 | 判定 |
| --- | --- | --- |
| 图不直写权威 journal／DB | `agents/classroom/*` 无 Session／UoW／SQL；`commit_node` 仅内存终态；Port 注明 Application／fencing 落库 | **P** |
| `task_semantics` 只读 | 节点仅读 `state["task_semantics"]`；无赋值改写；入口校验固定枚举 | **P** |
| 不宣称 FZ-05／生产 PostgresSaver 绿 | `checkpointer.build_postgres_checkpointer` → **`NotImplementedError`**；`uv.lock` **无** `langgraph-checkpoint-postgres` | **P（诚实未接线）** |

---

## 4. 依赖钉锁

| 项 | 证据 |
| --- | --- |
| `pyproject.toml` | `langgraph>=0.2,<1` |
| `uv.lock` | `langgraph` **0.6.11**；`langgraph-checkpoint` **3.0.1**（`importlib.metadata` 实测一致） |

---

## 5. 遗留债（不扩 scope）

| ID | 说明 | 严重度 |
| --- | --- | --- |
| R-IMP12-01 | 生产 `AsyncPostgresSaver`／`langgraph_runtime` **未接线**（占位抛错） | 中（产品／运维债） |
| R-IMP12-02 | 上游 `JsonPlusSerializer` `allowed_objects` deprecation warning | 低 |
| R-IMP12-03 | FZ-05／UAT／真 PG checkpointer／演练 **未执行** | 信息 |

无本波阻断缺陷（测红／红线破 → 无）。

---

## 6. 明确未宣称

发布签字 · FZ-05 全表 · UAT／真实模型 · 生产 PostgresSaver／`langgraph_runtime` · 全仓 Hook 本波复证

---

## 7. 下一步唯一动作

**北辰：问用户下一刀优先**——生产 checkpointer 接线／D 债／或其他切片。
