# 明镜 · RELEASE-1.0 · 切片 IMP-21d · MAP-06 抽检（F1-b ∪ SEC-3）

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | MAP-15.2-**06**（DRILL-F1-b ∪ DRILL-SEC-3／H2）；对照云舟 IMP-21a＋镇岳 IMP-21b（AC-H2-01～03） |
| 结论 | **有条件绿（进程内）**；MAP-06 进程内行可标「基本覆盖」；**D-04 仍因 Compose／YZ／真机缺口不可全关**；**≠** YZ／Compose／对外灰度／D-04 全关／发布签字 |

**硬句：** 本波＝独立复跑 `test_imp21_drill_fault.py`＋短注两场景否决对账；归档 ≠ 执行；合法迟到 ≠ fencing「晚写通过」。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/drills/test_imp21_drill_fault.py -q` | **6 passed**（0.44s） |
| `cd backend && uv run pytest tests/drills/test_imp15_drill_fault.py tests/drills/test_imp16_drill_fault.py tests/drills/test_imp17_drill_fault.py tests/drills/test_imp21_drill_fault.py -q` | **28 passed**（0.67s；关联回归旁证） |

未执行：Compose 真机 `LA_DRILL_FAULT=tool_unknown|late_tool_result`、YZ／K-03～05、sandbox 全路径、全仓 Hook 本波重跑、对外灰度、D-04／DRILL 全表签字。

玄武自报 `backend-quality` 441p 采信为旁证；明镜本波以 drills 独立复跑为准。

---

## 2. 短注两场景对账

| 场景 | 注入点（代码） | 期望（测） | 否决（测／审读） | 判定 |
| --- | --- | --- | --- | --- |
| **F1-b／MAP-06** `tool_unknown` | `await_tool_result_after_dispatch`：`force_tool_unknown_after_dispatch_if_active` → 吞回执；Run／action→`reconciling` | phase／status=`reconciling`；`result_visible=False`；`query_tool_by_token` 可走；二次同 slot `dispatch`→`TOOL_REDISPATCH_FORBIDDEN`；`dispatch_count==1` | **盲目重派**→拒；未用 `worker_crash`／`ckpt_write` 冒充 | **P（进程内）**；诚实：≠ 真 sandbox 超时 |
| **SEC-3／MAP-06** `late_tool_result` | `ingest_tool_result_archive`（SB-08a）：合法迟到写 `action_receipt`＋协调器通知；`fencing_late_write_passed=False` | AC-H2-01：仅收据／`notified_archive`；无 resume／draft／Commit；AC-H2-02：`refuse_archive_execute`→`ARCHIVE_EXECUTE_FORBIDDEN`（gate=SB-08a）；SB-08b 无 Grant／stale fencing→拒；重放幂等 no-op；伪造／错绑→`TOOL_TOKEN_REJECT` 无收据增量 | **恢复旧图／写草稿／Commit／再派发**→拒；合法归档**未**记 fencing 晚写通过 | **P（进程内）**；诚实：≠ YZ／真回调全路径 |

### AC-H2 交叉（镇岳 IMP-21b）

| ID | 断言落点 | 判定 |
| --- | --- | --- |
| **AC-H2-01** | `test_late_tool_result_archive_only_ac_h2`：收据＋通知；`resume_attempted`／`draft_written`／`message_committed`＝False；`fencing_late_write_passed=False` | **P** |
| **AC-H2-02** | `refuse_archive_execute` 四 op 拒；`require_sb08b_grant(grant=None)`→`EXECUTION_GRANT_REQUIRED` | **P** |
| **AC-H2-03** | 代码分入口 SB-08a／08b；伪造／错绑／重放拒；归档成功不置 fencing 晚写 True；stale fencing 执行面另拒 | **P（测＋审读）** |

### prod／正交／范围门禁

| 项 | 证据 | 判定 |
| --- | --- | --- |
| `production` + MAP-06 非 `off` | `test_production_refuses_map06` | **P** |
| `staging` 忽略 | `test_staging_ignores_map06` → effective=`off` | **P** |
| 同键扩展／禁第二套 env | `drill_fault.py` 单模块；十一取值共键；`tool_unknown`→`DRILL-F1-b`／`late_tool_result`→`DRILL-SEC-3` | **P（审读）** |
| 与 F2 正交 | 测默认 `la_drill_redis_fault=off` | **P（测）** |
| 两取值不互冒 | F1-b 测对账中；SEC-3 测迟到归档；helper override 分测 | **P** |

观测：`drill_fault_scene`／`drill_id` 由 helper 记录；真机武装日志未刮取。

---

## 3. MAP／D-04 裁定

| ID | 本波判定 | 说明 |
| --- | --- | --- |
| **MAP-15.2-06** | **有条件绿（进程内）** | F1-b 对账中＋禁重派；SEC-3 仅 SB-08a 收据＋执行面负向；缺口＝Compose／真 sandbox／YZ |
| **D-04** | **§15.2 进程内行可标「基本覆盖」；整体仍不可全关** | 01～11 进程内均有条件绿（＋09／12 既有）；**Compose／YZ／真机缺口仍在**；**≠** DRILL 全表绿／D-04 全关 |

对账表已回写：[切片6-夹具骨架 §2](./明镜-RELEASE-1.0-切片6-夹具骨架.md)。  
INDEX／evidence：`MAP-15.2-06.md`。

---

## 4. 覆盖空白／遗留风险

| 项 | 说明 |
| --- | --- |
| 账本边界 | 工具 Action／收据＝进程内 Memory 账本；**≠** PG 持久化 Action／收据表 |
| 真机路径 | 未跑 Compose／sandbox worker 真超时／真迟到回调 |
| SB-08b Grant | `ExecutionGrant` 仍为占位契约；执行门闸可测，≠ 生产全量 Grant 流 |
| 冻后迟到 | 冻检路径在 ingest 存在；本波夹具未专测「冻后迟到拒归档」 |

---

## 5. 明确未宣称

YZ／COND-MJ · Compose 真机 `LA_DRILL_FAULT` · DRILL 全表（01～12）已通 · **D-04 全关** · 对外灰度 · K-03～K-05 · 发布／演练签字 · sandbox 全路径绿

---

## 6. 下一步唯一动作

**北辰：问用户下一刀** — N 人工评阅／暂停／其他（Compose 真机／journal 总线／织梦关页等择一）。
