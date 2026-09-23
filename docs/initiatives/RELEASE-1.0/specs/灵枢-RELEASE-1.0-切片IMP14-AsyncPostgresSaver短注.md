# 灵枢 · RELEASE-1.0 · IMP-14 AsyncPostgresSaver 短注

| 字段 | 值 |
| --- | --- |
| 日期 | 2026-09-23 |
| 关闭 | **R-IMP13-01**（AsyncPostgresSaver 未装配）有条件闭合 |
| 承接 | IMP-13（sync 接线／P4-D1／API 拒装／冻检） |
| 非宣称 | ≠ FZ-05／UAT／对外灰度／云舟双轨演练全绿；≠ 镇岳 P4-D1 正式签字 |

## 选型

- **生产默认（有 `LANGGRAPH_DATABASE_URL`）**：`AsyncPostgresSaver` + `AsyncConnectionPool`。
- Worker：粘滞 event loop（`async_runtime.run_on_worker_loop`）+ Port／图 **`ainvoke`／`arun_turn`**。
- **禁止**对 AsyncSaver 调 sync `invoke`／`run_turn` 冒充绿（图／Port 双闸）。
- **兼容**：sync `PostgresSaver` 保留（`build_postgres_checkpointer`／`--sync` setup）；**非**有 DSN 时 worker 默认。
- Schema：`langgraph_runtime`；与业务 journal **非同事务**。

## 初始化

```bash
cd backend
# 默认 async setup — 非请求热路径
LANGGRAPH_DATABASE_URL=postgresql://… \
  uv run python scripts/setup_langgraph_checkpointer.py
# 兼容 sync：
#   … setup_langgraph_checkpointer.py --sync
```

## 调用栈（最小可证）

| 层 | 口径 |
| --- | --- |
| `checkpointer.build_async_postgres_checkpointer` | 官方 AsyncSaver + pool；serde／`refuse_api_process`／`run_setup=False` |
| `ClassroomTeachGraph.ainvoke`／`arun_turn` | 生产路径 |
| `TeachGraphPort.ainvoke`／`SkeletonTeachGraphAdapter` | 归一化出口 |
| `ClassroomV2Facade.process_claimed_run` | 有 `ainvoke` → 粘滞 loop；Fake 仅 sync 则回落 `invoke` |
| `agent_worker` 主循环 | **仍同步 poll**（债：未全量 async 化） |

## P4-D1（继承 IMP-13）

| 项 | 口径 |
| --- | --- |
| serde | `JsonPlusSerializer(pickle_fallback=False, allowed_json_modules=())` |
| 冻检 | `assert_checkpoint_writes_allowed`／`surface=checkpoint` |
| thread | `usr:<uid>:run:<rid>` |
| API | 禁持生产 ckpt／模型钥 |

权威实现：`backend/app/agents/classroom/checkpointer.py` · `graph.py` · `entrypoints/agent_worker/{teach_graph,async_runtime}.py`。
