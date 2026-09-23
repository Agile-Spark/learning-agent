# 明镜 · RELEASE-1.0 · 切片 IMP-15c · D-04 三行抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | MAP-15.2-**01／05／07**（DRILL-F7／F9／F1-c）进程内接线＋夹具；对照云舟 IMP-15a 短注 |
| 结论 | **有条件通过（三行进程内）**；**D-04 有条件部分关闭**；**≠** YZ／Compose／DRILL 全表／发布签字 |

**硬句：** 本波＝独立复跑 `test_imp15_drill_fault.py`＋短注三场景对账；其余 MAP 行仍开；禁止宣称演练全绿。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/drills/test_imp15_drill_fault.py -q` | **9 passed**（0.63s） |

未执行：Compose 真机 `LA_DRILL_FAULT=*`、YZ／K-03～05、全仓 Hook、MAP 02～04／06／08／10～11 本波、AC-M6／演练签字。

---

## 2. 短注三场景对账

| 场景 | 注入点（代码） | 期望（测） | 否决（测／审读） | 判定 |
| --- | --- | --- | --- | --- |
| **F7／MAP-01** `accept_precommit` | `accept_run`：`save_*` 后、`uow.commit()` **前** | 无 Run／journal；关钩同键可重受理 | 半写残留却成功 → 未触发 | **P（进程内）** |
| **F9／MAP-05** `help_reply` | `reply_node`（`explicit_help`）；Help 受理已在 accept 落库 | 受理保留；同键 replay；关钩补回复不双写 `run.accepted` | 误伤 Help 提交本身 → 未触发 | **P（进程内）**；诚实：≠ 独立 Help Command 表 |
| **F1-c／MAP-07** `ckpt_write` | `process_claimed_run`：`finalize_run` **之后** | 权威终态保留；二次 `finalize`→`CONFLICT_REJECT`；drain 不二次写终态 | 权威回滚／二次 Commit → 未触发 | **P（进程内）**；诚实：≠ 真 ckpt put 中间件故障 |

### prod 拒启口径

| 项 | 证据 | 判定 |
| --- | --- | --- |
| `production`／`prod` + 非 `off` | `test_production_refuses_non_off` → `ValidationError`／`LA_DRILL_FAULT` | **P** |
| `staging` 忽略挂接 | `test_staging_ignores_non_off` → effective=`off` | **P** |
| 与 F2 正交 | 测默认 `la_drill_redis_fault=off`；独立 `drill_fault.py` | **P（文档／测）** |

观测名：`drill_fault_scene`／`drill_id`／`drill_fault_events_total`（测断言 details；生命周期武装日志未本波真机刮取）。

---

## 3. MAP／D-04 裁定

| ID | 本波判定 | 说明 |
| --- | --- | --- |
| **MAP-15.2-01** | **有条件绿（进程内）** | `test_accept_precommit_no_half_write_then_retry`；缺口＝Compose 真机／API 杀进程 |
| **MAP-15.2-05** | **有条件绿（进程内）** | `test_help_reply_keeps_help_accept_no_double_write`；缺口＝独立 Help Command 落库后边界复核；≠ 整 Run 杀掉冒充 |
| **MAP-15.2-07** | **有条件绿（进程内）** | `test_ckpt_write_*`＋drain 禁二次 finalize；缺口＝真 checkpointer 写路径故障／YZ |
| **D-04** | **有条件部分关闭** | 仅关闭本波三行进程内债；**其余 MAP 行仍开**；≠ DRILL 全表／YZ |

对账表已回写：[切片6-夹具骨架 §2](./明镜-RELEASE-1.0-切片6-夹具骨架.md)。  
INDEX：`backend/tests/drills/evidence/INDEX.md`。

---

## 4. 明确未宣称

YZ／COND-MJ · Compose 真机 `LA_DRILL_FAULT` · DRILL 全表（01～12） · K-03～K-05 · 发布／演练签字 · Help Command 表级双写取证 · 真 AsyncPostgresSaver put 失败中间态

---

## 5. 下一步唯一动作

**北辰：问用户下一刀** — D-04 余行（MAP-02～04／06／08／10～11）／D-06／D-07／暂停。
