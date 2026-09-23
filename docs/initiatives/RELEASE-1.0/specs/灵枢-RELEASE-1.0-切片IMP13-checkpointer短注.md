# 灵枢 · RELEASE-1.0 · IMP-13 checkpointer 短注

| 字段 | 值 |
| --- | --- |
| 日期 | 2026-09-23 |
| 关闭 | **R-IMP12-01**（生产 checkpointer 接线）有条件闭合 |
| 后续 | **IMP-14** 已切生产默认 Async — 见 `灵枢-RELEASE-1.0-切片IMP14-AsyncPostgresSaver短注.md` |
| 非宣称 | ≠ FZ-05／UAT／对外灰度／云舟双轨演练全绿；≠ 镇岳 P4-D1 正式签字 |

## 选型（IMP-13 当时）

- **同步** `PostgresSaver` + `ConnectionPool`（worker sync `invoke`）— **现为兼容／local**。
- Schema：`langgraph_runtime`（DSN `search_path`）；与业务 journal **非同事务**。

## 初始化

见 IMP-14 短注（默认 async setup）。兼容：`setup_langgraph_checkpointer.py --sync`。

## P4-D1（书面确认 · 待镇岳抽检）

| 项 | 口径 |
| --- | --- |
| 包 | `langgraph-checkpoint-postgres>=3.0.5,<4` + `langgraph==0.6.11`（`uv.lock`） |
| serde | `JsonPlusSerializer(pickle_fallback=False, allowed_json_modules=())` |
| 禁止 | pickle 回落；`allowed_json_modules=True`；客户端直写 runtime 表当恢复源 |
| 冻检 | 写前 `assert_*_writes_allowed(..., surface=checkpoint)`；thread=`usr:<uid>:run:<rid>` |

权威实现 docstring：`backend/app/agents/classroom/checkpointer.py`。
