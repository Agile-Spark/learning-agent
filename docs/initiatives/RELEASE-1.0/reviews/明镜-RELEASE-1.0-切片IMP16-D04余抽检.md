# 明镜 · RELEASE-1.0 · 切片 IMP-16c · D-04 余行抽检（第二波）

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | MAP-15.2-**02／08／04**（DRILL-F8／F10／F1-a）进程内接线＋夹具；对照云舟 IMP-16a 短注 |
| 结论 | **有条件通过（三行进程内）**；**D-04 继续有条件部分关闭**；**≠** YZ／Compose／DRILL 全表／发布签字 |

**硬句：** 本波＝独立复跑 IMP-15＋IMP-16 drills＋短注三场景否决对账；余行（03／06／10／11…）仍开；禁止宣称演练全绿。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/drills/test_imp15_drill_fault.py tests/drills/test_imp16_drill_fault.py -q` | **14 passed**（0.64s） |

未执行：Compose 真机 `LA_DRILL_FAULT=*`、YZ／K-03～05、全仓 Hook 本波重跑、MAP 03／06／10／11、AC-M6／演练签字。

玄武自报 `backend-quality` 393p 采信为旁证；明镜本波以 drills 独立复跑为准。

---

## 2. 短注三场景对账

| 场景 | 注入点（代码） | 期望（测） | 否决（测／审读） | 判定 |
| --- | --- | --- | --- | --- |
| **F8／MAP-02** `accept_postcommit_lost` | `accept_run`：`uow.commit()` **之后**、返回体前 | 权威已有 Run／`run.accepted`；关钩同键 `replayed`＋原 `run_id`；消息不增 | **禁 commit 前假绿**（≠ F7）；双写新 Run → 未触发 | **P（进程内）** |
| **F10／MAP-08** `journal_write` | `journal.append`／`mark_run_started`／`finalize` 写路径前；drain 识别勿假终态 | 无 `run.started`／终态权威片段；drain `n==0` 不补写 | **裸片段续发进权威** → 未触发；未用 `ckpt_write`／整杀冒充 | **P（进程内）**；诚实：SSE 仅进程内可证 |
| **F1-a／MAP-04** `worker_crash` | `process_claimed_run`：claim／started 后、图 invoke 前；drain→`reclaim_after_worker_crash` | `queued`＋`active_attempt=2`；再 claim 终态 journal `attempt_no=2` | **只杀即失败**／仅 `STALE_FENCING` 无恢复 → 未触发 | **P（进程内）**；诚实：≠ 生产全量租约扫描 |

### prod／正交口径（第二波）

| 项 | 证据 | 判定 |
| --- | --- | --- |
| `production` + 第二波非 `off` | `test_production_refuses_second_wave` | **P** |
| 同键扩展／禁第二套 env | `drill_fault.py` 单模块；`_VALID_MODES` 含六取值 | **P（审读）** |
| 与 F2 正交 | 测默认 `la_drill_redis_fault=off` | **P（测）** |

观测：`drill_fault_scene`／`drill_id`（F8／F10／F1-a）断言于 AppError.details；真机武装日志未刮取。

---

## 3. MAP／D-04 裁定

| ID | 本波判定 | 说明 |
| --- | --- | --- |
| **MAP-15.2-02** | **有条件绿（进程内）** | commit **后**注入＋同键回放；缺口＝Compose／真客户端丢响应 |
| **MAP-15.2-08** | **有条件绿（进程内）** | journal 写失败中止裸片段；缺口＝真 SSE 路径／Compose |
| **MAP-15.2-04** | **有条件绿（进程内）** | reclaim→新 attempt→再跑；缺口＝真机租约扫描／YZ |
| **D-04** | **继续有条件部分关闭** | 已盖 01／05／07＋本波 02／08／04；**余行 03／06／10／11…仍开**；≠ DRILL 全表／YZ |

对账表已回写：[切片6-夹具骨架 §2](./明镜-RELEASE-1.0-切片6-夹具骨架.md)。  
INDEX／evidence：`MAP-15.2-02.md`／`08.md`／`04.md`。

---

## 4. 明确未宣称

YZ／COND-MJ · Compose 真机 `LA_DRILL_FAULT` · DRILL 全表（01～12） · MAP 03／06／10／11 · K-03～K-05 · 发布／演练签字 · 生产全量租约 reclaim · 真 SSE 裸片段取证

---

## 5. 下一步唯一动作

**北辰：问用户下一刀** — D-04 再余（MAP-03／06／10／11…）／D-06／D-07／暂停。
