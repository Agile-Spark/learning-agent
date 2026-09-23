# 云舟 · RELEASE-1.0 切片 IMP-17a · MAP 第三波三行演练注入钩子

| 项目 | 内容 |
| --- | --- |
| 性质 | **`LA_DRILL_FAULT` 取值扩展契约**（第三波三行）；**≠** 真机演练绿／YZ／AC-M6／Compose 全绿／DRILL 全表 |
| 权威期望 | [阶段② OPS／演练冻结](./云舟-RELEASE-1.0-阶段②-OPS与演练冻结.md) §2／§2.1（**DRILL-F3／F11／F12**）；方案 A §15.2-03／10／11 |
| 前两波（共存） | [切片 IMP-15](./云舟-RELEASE-1.0-切片IMP15-演练注入钩子.md) · [切片 IMP-16](./云舟-RELEASE-1.0-切片IMP16-演练注入钩子.md)（同键六值） |
| 先例／正交 | [切片6](./云舟-RELEASE-1.0-切片6-演练注入钩子.md) · `LA_DRILL_REDIS_FAULT`（F2；**禁合并冒充**） |
| 日期 | 2026-09-23 |
| 本档角色 | **云舟**＝取值／步骤／否决／门禁指针；**玄武**＝接线；**明镜**＝夹具／evidence；SSE 客户端夹具必要时 **织梦** |

> **红线：** **同一键** `LA_DRILL_FAULT` 扩展取值，**禁止**另起第二套 env／helper；禁止生产挂起（R-OPS-09）；本档或接线单测绿 **≠** YZ／Compose 真机绿。  
> **MAP-06／DRILL-F1-b／SEC-3** 权威已迁至 [切片 IMP-21](./云舟-RELEASE-1.0-切片IMP21-MAP06-演练注入钩子.md)（`tool_unknown`／`late_tool_result`）；**禁**借本三取值冒充。

---

## 0. 开关扩展（沿用 IMP-15／16 · 勿双套）

### 0.1 一键多值（第三波增量）

| 键 | 取值 | 语义（唯一） | MAP／DRILL |
| --- | --- | --- | --- |
| **`LA_DRILL_FAULT`** | `off`（默认） | 无注入 | — |
| | `accept_precommit` | （第一波）受理 commit **前**失败 | MAP-01／F7 |
| | `help_reply` | （第一波）Help 已提交后回复失败 | MAP-05／F9 |
| | `ckpt_write` | （第一波）权威后 ckpt **写**失败 | MAP-07／F1-c |
| | `accept_postcommit_lost` | （第二波）受理已提交后丢响应 | MAP-02／F8 |
| | `journal_write` | （第二波）journal 写失败 | MAP-08／F10 |
| | `worker_crash` | （第二波）执行中断→新 attempt 恢复 | MAP-04／F1-a |
| | **`sse_disconnect`** | 模拟 SSE／客户端断流（关页等价）；**Run 须继续**；重进靠快照＋journal 游标 | **MAP-03／F3** |
| | **`ckpt_incompat`** | 加载／恢复时 checkpoint／图版本 **不兼容** | **MAP-10／F11** |
| | **`stop_race`** | 近同时 `cancel` 与完成提交竞态 | **MAP-11／F12** |
| | （MAP-06） | **`tool_unknown`／`late_tool_result`** → 见 [切片 IMP-21](./云舟-RELEASE-1.0-切片IMP21-MAP06-演练注入钩子.md) | MAP-06 · F1-b／SEC-3 |

| 约定 | 说明 |
| --- | --- |
| 唯一 helper | **仍** `backend/app/core/drill_fault.py`；玄武扩展 `_VALID_MODES`／scene→drill_id／`is_*_active`／`raise_if_*`（或等价注入钩）；**禁**新模块／新 env 键 |
| 与 F2 正交 | 同 IMP-15 §0.1；同时非 `off` 时一次只武装一场景 |
| 与 `ckpt_write` 区分 | `ckpt_write`＝权威后 **写失败**（F1-c）；`ckpt_incompat`＝**读／恢复时 schema／图版本不兼容**（F11）；禁互冒 |
| Compose／example | 默认 `off`；注释指向本文＋IMP-15／16／21 |

### 0.2 门禁／观测（继承 IMP-15 · 不重开）

| 项 | 指针 |
| --- | --- |
| `APP_ENV` 门禁 | IMP-15 §0.2：local-like 挂接；prod 拒启；staging 忽略 |
| 解析／override | 同 `normalize_drill_fault_mode`／`set_drill_fault_mode_for_tests` |
| 观测标签 | `drill_fault_scene`／`drill_id`／`drill_fault_events_total`；武装日志 `map_drill_fault_armed` |
| 第三波 `drill_id` | `sse_disconnect`→`DRILL-F3`；`ckpt_incompat`→`DRILL-F11`；`stop_race`→`DRILL-F12` |

**禁止：** 单一 `fault`／`crash`／`disconnect` 标签冒充三场景；禁止无标签勾选 MAP-03／10／11。

### 0.3 否决总则（第三波增量）

| 否决 | 说明 |
| --- | --- |
| prod 挂接 | 同 IMP-15 |
| 断流即杀 Run | F3：SSE／关页导致 Run 被 cancel／fail 却勾选「Run 继续」 |
| 静默解旧 State | F11：用不兼容图／新 schema **静默**续跑旧 checkpoint |
| 双终态／脏 Commit | F12：同时出现 `succeeded`＋`cancelled`，或 cancel 胜出后仍 Commit 新助手消息 |
| 无关冒充 | 停 Redis／整杀 worker／与 F2／F6／前六取值混勾；**用本波冒充 MAP-06** |
| 宣称过度 | 本档／IMP-17b 单测绿 ≠ YZ／Compose 真机／DRILL 全表绿 |

### 0.4 本波范围门禁

| 在本波 | 不在本波 |
| --- | --- |
| MAP-15.2-**03／10／11**（F3／F11／F12） | **MAP-06**（权威 → [IMP-21](./云舟-RELEASE-1.0-切片IMP21-MAP06-演练注入钩子.md)） |
| 进程内／可测路径（snapshot＋游标、ckpt 版本拒、cancel CAS） | Compose 真机全路径 SSE／YZ／AC-M6 |

---

## 1. DRILL-F3／MAP-03 · `sse_disconnect`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=sse_disconnect`；local-like 重启 **api**（SSE 面）及必要时 **agent_worker** | Settings 挂接；武装 `drill_id=DRILL-F3` | staging／prod 误生效 |
| 2 | 注入点：Run **已在执行**（queued／running 等活跃态）；在 SSE 订阅／推送路径 **强制断开**（关连接、中止 generator、或等价「客户端关页」进程内模拟） | **Run 权威状态继续**（worker 不因断流 abort）；断流可观察 | 断流触发 cancel／fail Run；或仅测「连接关了」无 Run 续跑证据 |
| 3 | 重进：`GET .../snapshot`（或等价）＋ journal／事件 **游标（after_seq）** 续订 | 快照与游标可恢复进度；无重复权威用户／助手双写冒充续订 | 重进丢进度却勾「可恢复」；或重放导致双写权威 |
| 4 | 记录 | `drill_fault_scene=sse_disconnect` + run_id／after_seq（脱敏） | 用 `worker_crash`／杀进程冒充本行；宣称 Compose 真机关页绿 |

**玄武接线提示：** `api/v2/classroom_sse`（或 SSE 出口）在活跃 Run 上注入断流；断言侧以 `snapshot`／journal 游标为准（`application/snapshot.py`）。**勿**在 disconnect 钩子里调用 cancel。织梦：仅当后端夹具无法覆盖「关页→重进」最小客户端行为时补测。

**明镜夹具：** `tests/drills/` · MAP-15.2-03；evidence + INDEX；≠ Compose 真机／真浏览器关页。

---

## 2. DRILL-F11／MAP-10 · `ckpt_incompat`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=ckpt_incompat`；重启读／恢复 ckpt 的 **agent_worker**（及 teach graph 入口） | 武装 `drill_id=DRILL-F11` | 与 `ckpt_write`（写失败）混挂同一路径却勾 F11 |
| 2 | 注入点：checkpointer **load／restore**（或图版本／`schema_version` 对齐检查）时强制报「不兼容」——或注入伪造旧／错版本 blob 使兼容检查失败 | **安全失败**（明确拒绝续跑）**或** 业务级恢复入口（可观察）；失败可刮取 | 静默用**新图**解释旧 State 继续生成／Commit |
| 3 | 观察后续 | 无「假恢复成功」后的助手权威新 Commit；若提供恢复入口须显式、可测 | 吞掉不兼容并当正常 attempt 续跑 |
| 4 | 记录 | `drill_fault_scene=ckpt_incompat` + run_id／schema 或 graph 版本标记（脱敏） | 用 F1-c 写失败证据勾 MAP-10；无拒绝／恢复证据却勾选 |

**玄武接线提示：** teach graph／checkpointer 恢复入口（`agents/classroom/checkpointer` 或 `teach_graph_skeleton` 调图前）；建议 `raise_if_ckpt_incompat_fault()` 在 **load 后、invoke 前**。对齐灵枢 IMP-13／14 版本钉扎口径；**禁止**仅改写内存 State 冒充兼容。

**明镜夹具：** MAP-15.2-10；evidence；≠ YZ／真 PG 全量迁移不兼容矩阵。

---

## 3. DRILL-F12／MAP-11 · `stop_race`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=stop_race`；重启 **api**＋**agent_worker**（cancel 面与 finalize 面） | 武装 `drill_id=DRILL-F12` | staging／prod 误生效 |
| 2 | 注入点：近同时触发 **用户 stop／cancel** 与 **完成提交（finalize／succeeded 路径）**——进程内可编排「cancel_requested 已见」与「完成写」竞态窗口（升级既有 Memory／PG CAS） | **唯一终态**（`cancelled` **或** `succeeded`／`failed`／`limited` 之一）；事件流终态唯一 | 双终态并存；或 status／journal 互相矛盾 |
| 3 | cancel 胜出时 | **禁止**再 Commit 新助手权威消息；对齐既有 `finalize_run_from_graph` cancel-wins CAS | cancel 后仍写入新助手消息／succeeded 教学终态 |
| 4 | 记录 | `drill_fault_scene=stop_race` + run_id／终态／CAS 胜出方（脱敏） | 仅测「能 cancel」无竞态窗口；无唯一终态证据却勾 MAP-11 |

**玄武接线提示：** 升级 `cancel_run`＋`finalize_run_from_graph`（及 Memory／PG UoW CAS）；注入可令 finalize 路径在读 status 前后插入竞态窗，或强制二次写冲突可观测。可加 drain／API 侧编排，**勿**削弱既有 fencing／冻检。前端以终态事件为准（IX）；本波后端先证唯一终态即可。

**明镜夹具：** MAP-15.2-11；evidence；≠ Compose 真机双客户端竞态全绿。

---

## 4. 角色与未宣称

| 谁 | 做什么 |
| --- | --- |
| **云舟（本档 · IMP-17a）** | 第三波三取值语义、步骤／否决、门禁指针、观测映射；MAP-06 → IMP-21a |
| **玄武（IMP-17b）** | 扩展 `drill_fault.py`＋Settings 校验；三路径挂接；单测可触发 |
| **织梦（按需）** | 仅 SSE 关页／重进最小客户端夹具缺口时 |
| **明镜（IMP-17c）** | MAP-03／10／11 对账／evidence／抽检；D-04（MAP-06 → IMP-21） |

| 本档 **不** 宣称 |
| --- |
| YZ-AC／AC-M6／Compose 真机绿 |
| DRILL 全表（01～12）已通；**MAP-06**（见 IMP-21） |
| K-03～K-05 取证绿 |
| 玄武未接线前「第三波钩子已就绪」 |

---

## 5. HANDOFF 要点（云舟 → 玄武）

| 项 | 内容 |
| --- | --- |
| **完成** | IMP-17a 短注落盘；同键扩展 `sse_disconnect`／`ckpt_incompat`／`stop_race`；与前六值共存 |
| **环境变更** | example／Compose 注释可列新取值；默认仍 `off`；**未**宣称 Settings 已扩枚举 |
| **验证** | 文档对照 OPS §2／§2.1；**未**跑 drills／真机 |
| **监控** | 沿用 `drill_fault_scene`／`drill_id`；第三波三 ID 见 §0.2 |
| **回滚** | 键置 `off` 重启；prod 永不挂接 |
| **风险** | F3 断流误 cancel；F11 与 F1-c 混勾；F12 无竞态窗假绿；误开 MAP-06 |
| **开放 Q** | 0 |
| **下一步** | 玄武按本文接线 IMP-17b |
