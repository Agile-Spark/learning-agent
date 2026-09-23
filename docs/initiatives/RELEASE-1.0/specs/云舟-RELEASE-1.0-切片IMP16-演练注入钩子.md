# 云舟 · RELEASE-1.0 切片 IMP-16a · MAP 第二波三行演练注入钩子

| 项目 | 内容 |
| --- | --- |
| 性质 | **`LA_DRILL_FAULT` 取值扩展契约**（第二波三行）；**≠** 真机演练绿／YZ／AC-M6／Compose 全绿／DRILL 全表 |
| 权威期望 | [阶段② OPS／演练冻结](./云舟-RELEASE-1.0-阶段②-OPS与演练冻结.md) §2／§4（**DRILL-F8／F10／F1-a**）；方案 A §15.2-02／08／04 |
| 第一波（共存） | [切片 IMP-15](./云舟-RELEASE-1.0-切片IMP15-演练注入钩子.md) · `accept_precommit`／`help_reply`／`ckpt_write`（F7／F9／F1-c） |
| 先例／正交 | [切片6](./云舟-RELEASE-1.0-切片6-演练注入钩子.md) · `LA_DRILL_REDIS_FAULT`（F2；**禁合并冒充**） |
| 日期 | 2026-09-23 |
| 本档角色 | **云舟**＝取值／步骤／否决／门禁指针；**玄武**＝接线；**明镜**＝夹具／evidence |

> **红线：** **同一键** `LA_DRILL_FAULT` 扩展取值，**禁止**另起第二套 env／helper；禁止生产挂起（R-OPS-09）；本档或接线单测绿 **≠** YZ／Compose 真机绿。本档波次不碰 MAP 03／06／10／11；第三波见 [切片 IMP-17](./云舟-RELEASE-1.0-切片IMP17-演练注入钩子.md)（03／10／11）；**MAP-06** 见 [切片 IMP-21](./云舟-RELEASE-1.0-切片IMP21-MAP06-演练注入钩子.md)。

---

## 0. 开关扩展（沿用 IMP-15 · 勿双套）

### 0.1 一键多值（第二波增量）

| 键 | 取值 | 语义（唯一） | MAP／DRILL |
| --- | --- | --- | --- |
| **`LA_DRILL_FAULT`** | `off`（默认） | 无注入 | — |
| | `accept_precommit` | （第一波）受理 commit **前**失败 | MAP-01／F7 |
| | `help_reply` | （第一波）Help 已提交后回复失败 | MAP-05／F9 |
| | `ckpt_write` | （第一波）权威后 ckpt 写失败 | MAP-07／F1-c |
| | **`accept_postcommit_lost`** | 受理 **已提交** 后模拟「客户端丢响应」：同键须取回原 Run | **MAP-02／F8** |
| | **`journal_write`** | journal／增量追加 **写失败** | **MAP-08／F10** |
| | **`worker_crash`** | worker 执行中断／租约可回收 → 须 **新 attempt 业务级恢复** | **MAP-04／F1-a** |
| | （第三波） | **`sse_disconnect`／`ckpt_incompat`／`stop_race`** → 见 [切片 IMP-17](./云舟-RELEASE-1.0-切片IMP17-演练注入钩子.md) | MAP-03／10／11 · F3／F11／F12 |
| | （MAP-06） | **`tool_unknown`／`late_tool_result`** → 见 [切片 IMP-21](./云舟-RELEASE-1.0-切片IMP21-MAP06-演练注入钩子.md) | MAP-06 · F1-b／SEC-3 |

| 约定 | 说明 |
| --- | --- |
| 唯一 helper | **仍** `backend/app/core/drill_fault.py`；玄武扩展 `_VALID_MODES`／scene→drill_id／`is_*_active`／`raise_if_*`；**禁**新模块／新 env 键 |
| 别名 | **不**采用 `lease_reclaim` 作正式取值（易与「只测 fencing 负向」混淆）；文档／代码统一 **`worker_crash`** |
| 与 F2 正交 | 同 IMP-15 §0.1；同时非 `off` 时一次只武装一场景 |
| Compose／example | 默认 `off`；注释指向本文＋IMP-15／17／21 |

### 0.2 门禁／观测（继承 IMP-15 · 不重开）

| 项 | 指针 |
| --- | --- |
| `APP_ENV` 门禁 | IMP-15 §0.2：local-like 挂接；prod 拒启；staging 忽略 |
| 解析／override | 同 `normalize_drill_fault_mode`／`set_drill_fault_mode_for_tests` |
| 观测标签 | `drill_fault_scene`／`drill_id`／`drill_fault_events_total`；武装日志 `map_drill_fault_armed` |
| 第二波 `drill_id` | `accept_postcommit_lost`→`DRILL-F8`；`journal_write`→`DRILL-F10`；`worker_crash`→`DRILL-F1-a` |

**禁止：** 单一 `fault`／`crash` 标签冒充三场景；禁止无标签勾选 MAP-02／08／04。

### 0.3 否决总则（第二波增量）

| 否决 | 说明 |
| --- | --- |
| prod 挂接 | 同 IMP-15 |
| 双写受理 | F8：同键产生新 Run／新用户消息 |
| 裸片段续发 | F10：journal 写失败后仍向客户端发无依据流式片段进权威 |
| 只杀即失败 | F1-a：仅杀进程／STALE_FENCING 负向却无 **新 attempt 业务级恢复** 证据却勾选 |
| 无关冒充 | 停 Redis／与 F2／F6／第一波三场景混勾 |
| 宣称过度 | 本档／IMP-16b 单测绿 ≠ YZ／Compose 真机／DRILL 全表绿 |

---

## 1. DRILL-F8／MAP-02 · `accept_postcommit_lost`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=accept_postcommit_lost`；local-like 重启 **api** | Settings 挂接；武装 `drill_id=DRILL-F8` | staging／prod 误生效 |
| 2 | 注入点：受理短事务 **已成功 commit**（Run／用户消息权威已落）之后；**在返回 202／成功体之前**（或等价「响应写出口」）强制丢响应／抛可观察失败，使客户端视为未收到成功 | DB 侧 **已有** 原 Run；失败可观察 | 回滚已提交权威；或未提交却假装「丢响应」 |
| 3 | 同 `Idempotency-Key` 再请求（钩子可关或第二次不注入） | **取回原 `run_id`**；用户消息条数不增 | 新 Run／新消息（双写） |
| 4 | 记录 | `drill_fault_scene=accept_postcommit_lost` + 幂等键（脱敏）+ 原 run_id 前缀 | 用 `accept_precommit` 冒充本行；无证据勾 MAP-02 |

**玄武接线提示：** `accept_run`（或 API 受理）在 **commit／flush 成功之后**、序列化响应之前呼叫 `raise_if_accept_postcommit_lost_fault()`（建议名）；与 `accept_precommit` **互斥**（不同 mode）。升级既有 ADM-02／同键回放骨架，勿另起平行幂等表。

**明镜夹具：** `tests/drills/` · MAP-15.2-02／TC-DRILL-ADM-02；evidence + INDEX；≠ Compose 真机绿。

---

## 2. DRILL-F10／MAP-08 · `journal_write`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=journal_write`；重启写 journal 的 **api／agent_worker**（以实际写路径为准） | 武装 `drill_id=DRILL-F10` | 误伤 ckpt 写冒充本行（ckpt＝F1-c／`ckpt_write`） |
| 2 | 注入点：journal／增量追加 **写路径**（append／flush 权威片段）强制失败 | 失败可刮取；Run／草稿进入明确失败或暂停态 | 静默吞掉写失败 |
| 3 | 观察客户端／SSE／续发 | **中止**无恢复依据的裸片段续发；**不**把失败后的流式碎片写入权威 | 继续流式裸片段进权威／SSE |
| 4 | 记录 | `drill_fault_scene=journal_write` + run_id／attempt（脱敏） | 用整 worker 杀掉冒充本行 |

**玄武接线提示：** `modules/classroom/application/journal`（或等价 append）在写失败分支前／注入抛错；勿把注入放在「仅内存缓冲未写库」路径冒充「写失败」。与 `ckpt_write` 分离。

**明镜夹具：** MAP-15.2-08／TC-DRILL-JRN-01；evidence；≠ YZ／Compose。

---

## 3. DRILL-F1-a／MAP-04 · `worker_crash`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=worker_crash`；重启 **agent_worker** | 武装 `drill_id=DRILL-F1-a` | staging／prod 误生效 |
| 2 | 注入点：Run **执行中**（已 claim 租约、attempt 进行中）强制中断——进程内抛可观察失败 **或** 模拟租约过期／放弃续约，使租约可被回收 | 旧 attempt 中止可观察；租约可 reclaim | 仅 API 层失败、worker 从未持租却勾选 |
| 3 | 回收后由新 worker／同 drain **claim 新 attempt** | **业务级恢复**证据（新 attempt 续跑或明确业务安全路径）；API **无**模型直调 | **只杀即失败**／仅 `STALE_FENCING` 负向骨架无恢复证据却勾 F1-a |
| 4 | 记录 | `drill_fault_scene=worker_crash` + run_id／旧 attempt／新 attempt（脱敏） | 与 F1-c（`ckpt_write`）／F1-d 混勾；无恢复证据勾 MAP-04 |

**玄武接线提示：** `execute_run`／lease renew 路径或 drain 中段挂接；注入后须能走出 **lease reclaim → 新 attempt** 可测路径。禁止只 `os._exit` 而无测试可断言的恢复步骤。既有 fencing 负向可复用为前置，**本行必须另证恢复**。

**明镜夹具：** MAP-15.2-04；升级切片6「业务级恢复证据」缺口；≠「杀即失败」假绿。

---

## 4. 角色与未宣称

| 谁 | 做什么 |
| --- | --- |
| **云舟（本档 · IMP-16a）** | 第二波三取值语义、步骤／否决、门禁指针、观测映射 |
| **玄武（IMP-16b）** | 扩展 `drill_fault.py`＋Settings 校验；三路径挂接；单测可触发 |
| **明镜（IMP-16c）** | MAP-02／08／04 对账／evidence／抽检；D-04 余行裁定 |

| 本档 **不** 宣称 |
| --- |
| YZ-AC／AC-M6／Compose 真机绿 |
| DRILL 全表（01～12）已通；MAP 03／10／11（IMP-17）；**MAP-06**（IMP-21） |
| K-03～K-05 取证绿 |
| 玄武未接线前「第二波钩子已就绪」 |

---

## 5. HANDOFF 要点（云舟 → 玄武）

| 项 | 内容 |
| --- | --- |
| **完成** | IMP-16a 短注落盘；同键扩展三取值；与第一波共存 |
| **环境变更** | example／Compose 注释可列新取值；默认仍 `off`；**未**宣称 Settings 已扩枚举 |
| **验证** | 文档对照 OPS §2／§4；**未**跑 drills／真机 |
| **监控** | 沿用 `drill_fault_scene`／`drill_id`；第二波三 ID 见 §0.2 |
| **回滚** | 键置 `off` 重启；prod 永不挂接 |
| **风险** | F8 注入点放 commit 前 → 与 F7 假绿；F1-a 无恢复路径 → 只杀假绿 |
| **开放 Q** | 0 |
| **下一步** | 玄武按本文接线 IMP-16b |
