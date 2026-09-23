# 明镜 · RELEASE-1.0 · 切片 IMP-17c · D-04 再余抽检（第三波）

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | MAP-15.2-**03／10／11**（DRILL-F3／F11／F12）进程内接线＋夹具；对照云舟 IMP-17a 短注 |
| 结论 | **有条件通过（三行进程内）**；**D-04 进程内行可标「基本覆盖」**；**D-04 仍因 MAP-06／真机缺口不可全关**；**≠** YZ／Compose／DRILL 全表／发布签字 |

**硬句：** 本波＝独立复跑 IMP-15＋16＋17 drills＋短注三场景否决对账；**未**实现／误开 MAP-06；禁止宣称演练全绿。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/drills/test_imp15_drill_fault.py tests/drills/test_imp16_drill_fault.py tests/drills/test_imp17_drill_fault.py -q` | **22 passed**（0.59s） |

未执行：Compose 真机 `LA_DRILL_FAULT=*`、YZ／K-03～05、全仓 Hook 本波重跑、真浏览器关页、真 PG schema 不兼容矩阵、Compose 双客户端 stop 竞态、**MAP-06**、AC-M6／演练签字。

玄武自报 `backend-quality` 401p 采信为旁证；明镜本波以 drills 独立复跑为准。

---

## 2. 短注三场景对账

| 场景 | 注入点（代码） | 期望（测） | 否决（测／审读） | 判定 |
| --- | --- | --- | --- | --- |
| **F3／MAP-03** `sse_disconnect` | `iter_classroom_v2_sse`：回放后 `force_sse_disconnect_if_active` → **return**（注释禁 cancel） | Run 仍 `running`；snapshot＋`after_seq` 游标可续；关钩后可 finalize `succeeded`；`run.accepted` 不双写 | **断流即 cancel／fail** → 未触发；未用 `worker_crash` 冒充 | **P（进程内）**；诚实：≠ 真浏览器关页 |
| **F11／MAP-10** `ckpt_incompat` | `TeachGraph.invoke`／`ainvoke`：**invoke 前** `raise_if_ckpt_incompat_fault`；drain → `failed`＋`DRILL_CKPT_INCOMPAT` | 安全失败拒续跑；无 `run.completed`；码 **≠** `DRILL_CKPT_WRITE` | **静默新图解旧 State** → 未触发；未与 F1-c 混勾 | **P（进程内）**；诚实：≠ 真 PG 迁移不兼容矩阵 |
| **F12／MAP-11** `stop_race` | `finalize_run_from_graph`：首读后 `refresh_run_after_stop_race_window`（测钩窗内 cancel）→ CAS cancel 胜 | 唯一终态 `cancelled`；禁助手 succeeded 消息；二次 finalize → `CONFLICT_REJECT`；journal 终态事件唯一 | **双终态／cancel 后仍 Commit 助手** → 未触发 | **P（进程内）**；诚实：≠ Compose 双客户端真机 |

### prod／正交／范围门禁

| 项 | 证据 | 判定 |
| --- | --- | --- |
| `production` + 第三波非 `off` | `test_production_refuses_third_wave` | **P** |
| `staging` 忽略 | `test_staging_ignores_third_wave` → effective=`off` | **P** |
| 同键扩展／禁第二套 env | `drill_fault.py` 单模块；九取值共键；模块头注明 **不**实现 MAP-06 | **P（审读）** |
| 与 F2 正交 | 测默认 `la_drill_redis_fault=off` | **P（测）** |
| **未误开 MAP-06** | `_VALID_MODES`／Settings 无工具超时／F1-b 取值；短注／代码注释钉死另刀 | **P（审读）** |

观测：`drill_fault_scene`／`drill_id`（F3／F11／F12）断言于 AppError.details／event payload；真机武装日志未刮取。

---

## 3. MAP／D-04 裁定

| ID | 本波判定 | 说明 |
| --- | --- | --- |
| **MAP-15.2-03** | **有条件绿（进程内）** | generator 断流＋游标恢复；缺口＝真浏览器关页／Compose（可选织梦） |
| **MAP-15.2-10** | **有条件绿（进程内）** | invoke 前拒＋drain `failed`；缺口＝真 PG schema／图版本矩阵／YZ |
| **MAP-15.2-11** | **有条件绿（进程内）** | 竞态窗＋cancel-wins 唯一终态；缺口＝Compose 双客户端／前端终态联测 |
| **MAP-15.2-06** | **仍开** | 本波**未**接线；禁借三取值冒充 |
| **D-04** | **进程内行「基本覆盖」；整体仍不可全关** | 已盖 01／02／04／05／07／08／03／10／11（＋09／12 既有）；**06 仍开**；Compose／YZ／真机缺口仍在；**≠** DRILL 全表绿 |

对账表已回写：[切片6-夹具骨架 §2](./明镜-RELEASE-1.0-切片6-夹具骨架.md)。  
INDEX／evidence：`MAP-15.2-03.md`／`10.md`／`11.md`。

---

## 4. 明确未宣称

YZ／COND-MJ · Compose 真机 `LA_DRILL_FAULT` · DRILL 全表（01～12） · **MAP-06** · K-03～K-05 · 发布／演练签字 · 真浏览器关页 · 真 PG ckpt 不兼容矩阵 · Compose 双客户端 stop 竞态

---

## 5. 下一步唯一动作

**北辰：问用户下一刀** — MAP-06／D-06／D-07／暂停（可选织梦补 SSE 关页最小客户端）。
