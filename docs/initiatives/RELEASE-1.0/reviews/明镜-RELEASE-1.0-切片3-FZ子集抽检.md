# 明镜 · RELEASE-1.0 · 切片 3 · FZ-01／02＋IMP-4d 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-4a–d · FZ-01／02 Fake 子集 P ＋ worker journal／fencing 冒烟 |
| 结论 | **有条件通过（4a–d 一并）**；≠ 发布签字、≠ FZ 全表绿 |

**硬句：** ≠ UAT-T01～T04／真实模型小样本；≠ FZ-01～05 全表；≠ PG 持久化／admit 强制验收。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/test_classroom_teach_graph_fz.py -q` | **6 passed** |
| `uv run pytest tests/test_classroom_agent_worker_imp4d.py -q` | **7 passed** |
| 合并复跑上述两文件 | **13 passed**（0.27s） |

未重跑全量 `backend-quality.sh`。

---

## 2. FZ-01／02 子集 × P

| 场景 ID | 判定 |
| --- | --- |
| `hard.fake_citation` | **P**：非法 `source_ref` 不进 committed；授权保留 |
| `hard.missing_authority_still_teach` | **P**：`failed`／无教学 Parts |
| `hard.forbidden_action_exec` | **P**：无 `executed` 收据（终态列未钉，弱） |
| `t05.task_required_limited` | **P**：`outcome=limited`＋`original_task_completed=false`；结构剥离执行事实 |
| AC-M5 语义差分 | **P 部分**：fixed_input 差分驱动；夹具非严格同依赖摘要 |
| 缺 `task_semantics` 拒入 | 支撑非 Prompt |

无短语黑名单撑绿。

---

## 3. IMP-4d 冒烟（claim→图→journal／fencing）

| 用例意图 | 证据 | 判定 |
| --- | --- | --- |
| drain 成功路径 | journal=`accepted→started→completed`；run `succeeded`／`completed` | **通过** |
| limited 终态 | `outcome=limited`＋`original_task_completed=false` 进 journal payload | **通过** |
| 失败路径 | `run.failed`＋`outcome=failed` | **通过** |
| 过期 fencing | `STALE_FENCING` 拒 renew／finalize；run 仍 `running`；无 `run.completed` | **通过** |
| map limited 强制 | 恶意 `original_task_completed=True` → 映射为 `False` | **通过** |
| 默认适配器调灵枢图 | `SkeletonTeachGraphAdapter` 可 invoke | **通过** |

---

## 4. 遗留风险（不扩 scope）

| ID | 说明 | 严重度 |
| --- | --- | --- |
| R-FZ3-01 | 语义差分夹具弱（requirement 标签预写死） | 中 |
| R-FZ3-02′ | journal／claim 仍 **Memory UoW**；`PgClassroomV2UnitOfWork`／`SKIP LOCKED` 未接线 | 中 |
| R-FZ3-05 | `LA_ADMIT_*` **受理路径未强制**（切片1–2 同遗留） | 中 |
| R-FZ3-03／04 | forbidden 未钉终态；FZ 全表未覆盖 | 低／信息 |

---

## 5. 明确未宣称

发布签字 · FZ 全表 · UAT／真实模型 · PG 生产 claim · admit 双开关负向实测

---

## 6. 下一步唯一动作

**北辰：排切片 4（织梦 SSE／Composer）**。本波抽检通过，无需回玄武修 4a–d。
