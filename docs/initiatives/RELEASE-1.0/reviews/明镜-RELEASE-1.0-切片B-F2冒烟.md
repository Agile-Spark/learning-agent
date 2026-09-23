# 明镜 · RELEASE-1.0 · 切片 B · F2／IMP-10 冒烟

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | MAP-15.2-09／DRILL-F2a·F2b **进程内**冒烟；D-02 |
| 结论 | **有条件绿（进程内）**；**≠** AC-M6／YZ／真机 Compose 全绿 |

**硬句：** 本波＝独立复跑 `test_imp10_redis_fault.py`＋接线审读；真机 Compose F2a／b **未跑**；禁止勾 `AC-M6-N／S／ALL` 交付绿。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/drills/test_imp10_redis_fault.py -v` | **12 passed**（1.05s） |

未执行：真机 Compose `LA_DRILL_REDIS_FAULT=notify|session`、YZ／K-03～05、全仓 Hook、AC-M6 签字。

---

## 2. 审读清单（必须项）

| 项 | 证据 | 判定 |
| --- | --- | --- |
| notify ≠ session | `notify` 只触 `InProcessRedisNotify`；`session` 只触 `_guard_session_authority`／`check_redis`；交叉测：N 下 session 可读、S 下 notify 仍可 publish | **P** |
| ready 不因 N 单独失败 | `health_ready`：`required_failed` 仅 DB／`redis_session`；N→`redis_notify=degraded`＋200／`ok`；`test_f2a_ready_*` | **P** |
| S fail-closed | session get／put 抛 `SessionStoreUnavailableError`；ready 503／`not_ready`／`redis_fault_domain=S`；`test_session_fault_*`／`test_f2b_ready_*` | **P** |
| 禁整 Redis 冒充 F2a | 测文件头注释＋云舟钩子 §1 否决；无「stop redis」路径冒充 N；标签 `redis_fault_domain=N\|S`（禁单一 `redis_down`） | **P**（文档／测）；真机红线未演练 |
| SSE／journal 补读 | F2a 下 `list_journal_page` 仍有事件；SSE 循环 N miss→journal poll（进程内） | **P**（冒烟）；≠ 真机多副本 SSE |

唯一 helper：`app/core/redis_fault.py`（与云舟 IMP-10a 一致）。

---

## 3. 债／MAP 状态

| ID | 本波判定 | 说明 |
| --- | --- | --- |
| **MAP-15.2-09** | **有条件绿（进程内）** | 自动化 12p；钩子＋N／S 分离＋ready 语义齐。**缺口：** Compose 真机；禁整 Redis 停冒充须运维纪律。≠ AC-M6 全绿 |
| **D-02**（F2／MAP-09 进程债） | **建议有条件关闭** | 相对切片 6「BLOCKED」升级。条件＝真机 Compose／YZ／`AC-M6-*` 取证未齐 → **禁止**扩读为 M6／YZ 绿 |

INDEX：F2a／F2b → PASS（进程内）；见 `backend/tests/drills/evidence/INDEX.md`。

---

## 4. 明确未宣称

`AC-M6-N／S／ALL` 全绿 · YZ／K-03～05 · 真机 Compose F2 · DRILL-F2c／M6-C · 停整 Redis 等价 S 的真机签字

---

## 5. 下一步唯一动作

**北辰：问用户是否开 C／LangGraph／D；并确认 D-02 是否按上表有条件关闭。**
