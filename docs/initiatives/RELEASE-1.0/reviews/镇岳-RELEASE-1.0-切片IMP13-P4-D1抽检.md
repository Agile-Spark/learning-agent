# 镇岳 · RELEASE-1.0 · 切片 IMP-13 · P4-D1 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 镇岳（安全工程师） |
| 日期 | 2026-09-23 |
| 范围 | **P4-D1** 仅：checkpointer 包钉扎 + 安全 serde 书面确认；旁证 API 拒装 |
| 权威 | [T06/C-SEC 冻结 P4-D1](../specs/镇岳-RELEASE-1.0-阶段②-T06与C-SEC冻结.md)；[灵枢 IMP-13 短注](../specs/灵枢-RELEASE-1.0-切片IMP13-checkpointer短注.md)；`backend/app/agents/classroom/checkpointer.py` |
| 结论 | **有条件确认** |
| 非宣称 | ≠ 全量 C-SEC／SEC 签字；≠ P4-D2～D5／P5 全绿；≠ FZ-05／UAT／灰度／演练；≠ 发布准入 |

**硬句：** pickle 回落与 `allowed_json_modules=True` 在生产装配路径已显式关闭；包经 `uv.lock` 钉死。**残余**依赖「客户端不可直写 runtime 表」（属 **P4-D2**）及 msgpack／LC 构造复活面。

---

## 1. 抽检项

| # | 口径 | 证据 | 判定 |
| --- | --- | --- | --- |
| 1 | 包版本钉扎（禁飘） | `pyproject.toml`：`langgraph-checkpoint-postgres>=3.0.5,<4`（有上界）；`uv.lock`：**3.0.5** + sha256；联测旁证 `langgraph==0.6.11`、`langgraph-checkpoint==3.0.1` | **P**（锁文件钉死；声明式非 `*`） |
| 2 | 安全 serde | `build_safe_checkpoint_serde()` → `JsonPlusSerializer(pickle_fallback=False, allowed_json_modules=())`；`build_postgres_checkpointer`／`build_memory_checkpointer` 均注入 | **有条件 P**（见 §2） |
| 3 | API 拒装生产 checkpointer | `refuse_api_process`：`SERVICE_NAME=api` → `RuntimeError`；`teach_graph.resolve/build` 双闸；`entrypoints/api`／`main` **无** checkpointer 装配；测 `test_refuse_api_*`／`test_worker_factory_refuses_api_service` | **P** |

方法：读码 + 上游 `JsonPlusSerializer` 源码核对；**未**跑全量 `backend-quality.sh`（非本波必要）。

---

## 2. serde 核对（相对灵枢自称）

| 声称 | 实测 | 安全含义 |
| --- | --- | --- |
| `pickle_fallback=False` | 默认即为 False；`loads_typed` 仅在 fallback=True 时 `pickle.loads`；False 时 type=`pickle` → `NotImplementedError` | **关闭 pickle 反序列化路径**（P4-D1 核心） |
| `allowed_json_modules=()` | 空元组在上游为 **falsy** → `_allowed_modules is None`，与默认 `None` **等价**；**并非**「空白名单拒一切构造」 | 仍禁止危险的 `True`；**未**额外收紧 LC／msgpack 构造复活 |
| 禁止客户端可控恶意 payload | 装配侧诚实；官方 docstring 仍写：若攻击者**直写** checkpoint 库，反序列化可触发代码执行（msgpack ext／LC reviver） | 须靠 **P4-D2**（独立角色／禁客户端直写）补齐；本项 alone ≠ 库被写死仍安全 |

旁证缺口（不升格为 P4-D1 红，记残余）：

- `ClassroomTeachGraph` 默认 `MemorySaver()` **未**挂 `build_safe_checkpoint_serde`（单测／Fake 默认；worker 显式 `use_memory_checkpointer=False` + 注入 safe 路径）。
- `setup_postgres_checkpointer` 用 `PostgresSaver.from_conn_string` **未**显式传 serde（仅 bootstrap 建表；非热路径恢复源）。
- `build_postgres_checkpointer(service_name=None)` 可跳过 API 闸（worker 路径始终传入；防误用未 fail-closed）。

---

## 3. 资产与边界（摘要）

| 面 | 说明 |
| --- | --- |
| 资产 | `langgraph_runtime` checkpoint blobs；反序列化发生在 **agent_worker** |
| 信任边界 | API 不得持生产 checkpointer／模型钥（L1／IMP-13c）；客户端不得把直写 runtime 表当恢复源 |
| 本波确认 | 钉锁 + pickle 关 + API 拒装 |
| 本波不确认 | DB 角色隔离（P4-D2）、fencing／冻后禁写全表（P4-D3～D5） |

---

## 4. 风险等级摘要

| 等级 | 项 | 处置 |
| --- | --- | --- |
| **中（残余）** | 库被直写时 msgpack／LC 构造复活仍可能 RCE（上游已知） | 依赖 P4-D2／网络 ACL；本波不宣称已灭 |
| **低** | `allowed_json_modules=()` 文案易误解为 deny-all | 实现可后续改为显式文档对齐；不阻断 P4-D1 有条件确认 |
| **低** | `graph.py` 默认裸 `MemorySaver`；`service_name` 可选绕过 | 生产入口已走安全装配；建议后续 fail-closed 加固 |
| **信息** | 上游 `allowed_objects` deprecation（R-IMP12-02） | 非本波阻断 |

**无** P4-D1 口径下的阻断级缺陷（无飘版本、无生产装配 `pickle_fallback=True`／`allowed_json_modules=True`、API 拒装可证）。

---

## 5. 发布结论（窄口径）

| 项 | 结论 |
| --- | --- |
| **P4-D1** | **有条件确认**（书面抽检通过条件见上） |
| 条件 | （1）生产／staging 仅经 `build_*` + worker 注入；（2）不得以本结论替代 P4-D2；（3）不得对外宣称「反序列化面已绝对安全」 |
| 全量 SEC／发布 | **不绿** |

---

## 6. 开放 Q-ID

（0）本波未向 `OPEN-QUESTIONS` 新增项。

---

## 7. 下一步

明镜继续 IMP-13 质量抽检；P4-D2（库角色／禁客户端直写）另波。
