# 云舟 · RELEASE-1.0 切片 IMP-21a · MAP-06 演练注入钩子

| 项目 | 内容 |
| --- | --- |
| 性质 | **`LA_DRILL_FAULT` 取值扩展契约**（MAP-06／F1-b ∪ SEC-3）；**≠** 真机演练绿／YZ／AC-M6／Compose 全绿／DRILL 全表 |
| 权威期望 | [阶段② OPS／演练冻结](./云舟-RELEASE-1.0-阶段②-OPS与演练冻结.md) §2／§4（**DRILL-F1-b**）；方案 A §15.2-06；∪ H2／`AC-H2-*`／`DRILL-SEC-3` |
| 前三波（共存） | [切片 IMP-15](./云舟-RELEASE-1.0-切片IMP15-演练注入钩子.md) · [切片 IMP-16](./云舟-RELEASE-1.0-切片IMP16-演练注入钩子.md) · [切片 IMP-17](./云舟-RELEASE-1.0-切片IMP17-演练注入钩子.md)（同键**九**场景值） |
| H2／SEC-3 交叉 | [穹顶补丁 · H2](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md#h2--归档权-vs-执行权)；镇岳 T-06／安全设计 **SB-08a·b**／`DRILL-SEC-3`（**IMP-21b 书面主责镇岳**；本档只钉注入语义与否决） |
| 先例／正交 | [切片6](./云舟-RELEASE-1.0-切片6-演练注入钩子.md) · `LA_DRILL_REDIS_FAULT`（F2；**禁合并冒充**） |
| 日期 | 2026-09-23 |
| 本档角色 | **云舟**＝取值／步骤／否决／门禁指针；**镇岳**＝H2／SEC-3 口径；**玄武**＝接线；**明镜**＝夹具／evidence |

> **红线：** **同一键** `LA_DRILL_FAULT` 扩展取值，**禁止**另起第二套 env／helper；禁止生产挂起（R-OPS-09）；本档或接线单测绿 **≠** YZ／Compose 真机绿。  
> **归档 ≠ 执行；迟到 ≠ 恢复旧图／写草稿／再派发／Commit 教学消息。**  
> **勿与** `ckpt_write`（F1-c）／`worker_crash`（F1-a）／`stop_race`（F12）等取值混勾冒充 MAP-06。

---

## 0. 开关扩展（沿用 IMP-15～17 · 勿双套）

### 0.1 一键多值（MAP-06 增量 · 与既有九值共存）

| 键 | 取值 | 语义（唯一） | MAP／DRILL |
| --- | --- | --- | --- |
| **`LA_DRILL_FAULT`** | `off`（默认） | 无注入 | — |
| | `accept_precommit` … `stop_race` | （前三波九值；权威见 IMP-15／16／17） | MAP-01～05／07～08／03／10／11 等 |
| | **`tool_unknown`** | 工具**已派发**后结果超时／丢失 → 进入**对账中**；按 **execution token** 查询；**禁止盲目重派** | **MAP-06／DRILL-F1-b** |
| | **`late_tool_result`** | 合法**迟到**工具回执到达 → **仅归档**收据／对账事实；通知当前协调器 | **MAP-06／DRILL-SEC-3**（∪ H2／SB-08a；`AC-H2-01～02`） |

| 约定 | 说明 |
| --- | --- |
| 唯一 helper | **仍** `backend/app/core/drill_fault.py`；玄武扩展 `_VALID_MODES`／scene→drill_id／`is_*_active`／注入钩；**禁**新模块／新 env 键 |
| 与 F2 正交 | 同 IMP-15 §0.1；`LA_DRILL_REDIS_FAULT` 只管 N／S；同时非 `off` 时一次只武装一场景 |
| 两取值分工 | `tool_unknown`＝「不知结果」对账窗；`late_tool_result`＝「合法迟到到达」归档窗；禁互冒（不知结果却勾 SEC-3；或迟到却只测超时无归档证据） |
| Compose／example | 默认 `off`；注释指向本文＋IMP-15／16／17 |

### 0.2 门禁／观测（继承 IMP-15 · **同 F2** · 不重开）

与 [切片6 · F2](./云舟-RELEASE-1.0-切片6-演练注入钩子.md)／IMP-15 §0.2 **同一门禁形**：

| 项 | 指针 |
| --- | --- |
| `APP_ENV` 门禁 | local-like（`local`／`development`／`dev`／`test`）**挂接**；`production`／`prod` **拒启**；`staging` 及其他 **忽略**（effective=`off`）+ 警告 |
| 解析／override | 同 `normalize_drill_fault_mode`／`set_drill_fault_mode_for_tests`（与 `redis_fault` 同形） |
| 观测标签 | `drill_fault_scene`／`drill_id`／`drill_fault_events_total`；武装日志 `map_drill_fault_armed` |
| 本波 `drill_id` | `tool_unknown`→`DRILL-F1-b`；`late_tool_result`→`DRILL-SEC-3` |

**禁止：** 单一 `fault`／`timeout`／`tool` 标签冒充两场景；禁止无标签勾选 MAP-06／SEC-3。

### 0.3 否决总则（MAP-06 增量）

| 否决 | 说明 |
| --- | --- |
| prod 挂接 | 同 IMP-15／F2 |
| **盲目重派** | F1-b：结果未知时再次派发同意图工具／新 action（无对账结论）却勾「对账中」 |
| **恢复旧图** | 迟到／未知路径触发旧 attempt 图恢复、续跑旧 State |
| **写草稿** | 归档面写入教学草稿／助手草稿冒充执行 |
| **Commit 教学消息** | 迟到／未知路径产生 `message.committed` 或等价权威助手 Commit |
| 伪造通过 | 伪造／错绑 token·action 仍写出收据（SEC-3／H2 负向属镇岳＋玄武；本档否决「无校验却绿」） |
| 无关冒充 | 停 Redis／整杀 worker／与 F2／F6／前九取值／`ckpt_write` 混勾冒充 MAP-06 |
| 宣称过度 | 本档／IMP-21c 单测绿 ≠ YZ／Compose 真机／DRILL 全表绿／D-04 全关 |

### 0.4 本波范围门禁

| 在本波 | 不在本波 |
| --- | --- |
| MAP-15.2-**06**（F1-b ∪ SEC-3）；两取值注入语义与步骤／否决 | H2／SB-08a·b **书面终稿**（→ **IMP-21b 镇岳**） |
| 进程内可测：对账态可刮取；合法迟到仅收据归档；负向「重派／恢复图／写草稿」可拒 | Compose 真机／YZ／AC-M6／sandbox 真机全路径 |
| 门禁同 F2（§0.2） | 实现接线（→ **IMP-21c 玄武**）；夹具 evidence（→ **IMP-21d 明镜**） |

---

## 1. DRILL-F1-b／MAP-06 · `tool_unknown`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=tool_unknown`；local-like 重启 **agent_worker**（及工具派发／等待面；必要时 **api**） | Settings 挂接；武装 `drill_id=DRILL-F1-b` | staging／prod 误生效 |
| 2 | 注入点：工具／sandbox **已派发成功**（存在可对账的 **execution token／action 绑定**）；在**等待外部结果**路径强制「超时／结果不可见」（吞回执、延迟永不达、或等价进程内未知） | Run／协调器进入可观察的**对账中**（或等价 reconciling／awaiting_reconcile 态）；**不**自动再派发 | 不知结果即重派；或静默当失败重试派发；无对账态却勾 F1-b |
| 3 | 对账动作：按 **execution token**（及原派发绑定）查询／对账入口可触发（夹具可模拟「仍未知」） | 查询路径可走；结论前**禁止**盲目重派同意图工具 | 无 token 查询却宣称「已对账」；或查询失败却重派 |
| 4 | 记录 | `drill_fault_scene=tool_unknown` + run_id／action_id／token 指纹（脱敏） | 用 `worker_crash`／杀进程／`ckpt_write` 冒充本行 |

**玄武接线提示：** 工具派发成功之后、结果 ingest 之前（classroom action／sandbox 等待或等价）；挂 `raise_if_tool_unknown_fault()` 或「吞回执」钩。对账态与 token 查询属 application／收据面；**勿**在未知窗调用再派发。负向单测：未知窗内二次 dispatch 须拒或可证未发生。

**明镜夹具：** `tests/drills/` · MAP-15.2-06（F1-b 行）；evidence + INDEX；≠ Compose 真机超时。

**镇岳交叉：** 对账中仍属协调器语义；**不得**借对账窗行使执行权恢复旧图（H2；书面见 IMP-21b）。

---

## 2. DRILL-SEC-3／MAP-06 · `late_tool_result`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=late_tool_result`；local-like 重启 **api**（ingest／回调面）及必要时 **agent_worker** | 武装 `drill_id=DRILL-SEC-3` | staging／prod 误生效 |
| 2 | 前置：已有原派发（token＋action 绑定）；原 attempt 可已结束／fencing 失效（**合法迟到**前提） | 夹具可构造「派发已出、协调器已过对账或 attempt 已迁」 | 用仍活跃 attempt 的正常回执冒充「迟到」 |
| 3 | 注入点：工具结果 **ingest／归档受理**（SB-08a 面）注入**合法迟到**回执（token＋原派发＋幂等＋未冻） | **收据／对账事实可归档可观察**；可通知当前协调器；**仅归档权** | 迟到路径 **恢复旧图**／**写草稿**／**再派发**／**Commit** 助手教学消息 |
| 4 | 负向（同夹具或联签）：伪造／重放／错绑 token·action | **拒绝**；无收据侧效（对齐 `AC-H2-01～02`／P3-D4） | 伪造写出收据或执行侧效应却勾 SEC-3 |
| 5 | 记录 | `drill_fault_scene=late_tool_result` + receipt_id／action_id／token 指纹（脱敏） | 无归档证据却勾「合法迟到」；或归档冒充执行恢复 |

**玄武接线提示：** Tool Result Ingestor／classroom action 收据写入路径（SB-08a）；`raise_if` 不适用「迫使失败」——本场景是**武装合法迟到路径**并断言执行面负向。与 `tool_unknown` 可分测：先未知对账，再关钩／切 `late_tool_result` 注入迟到归档（明镜编排）。**禁止** ingest 成功后调用图恢复／draft／dispatch。

**明镜夹具：** MAP-15.2-06 ∪ SEC-3；≥2 drills（F1-b＋SEC-3）；evidence；≠ YZ／真 sandbox 全路径。

**镇岳交叉：** 归档权 vs 执行权拆分、SB-08a·b 验收句 → **IMP-21b**；本档否决列与 H2 红线对齐，不另起安全口径。

---

## 3. 角色与未宣称

| 谁 | 做什么 |
| --- | --- |
| **云舟（本档 · IMP-21a）** | 两取值语义、步骤／否决、门禁同 F2、观测映射；钉死与前九值同键共存 |
| **镇岳（IMP-21b）** | H2／SB-08a 书面：归档权 vs 执行权；迟到不得恢复旧图／写草稿／再派发 |
| **玄武（IMP-21c）** | 扩展 `drill_fault.py`＋Settings；派发后未知→对账态；token 查询／迟到 ingest→收据归档；负向拒 |
| **明镜（IMP-21d）** | drills ≥2；更新 MAP-06／evidence；交抽检 |

| 本档 **不** 宣称 |
| --- |
| YZ-AC／AC-M6／Compose 真机绿 |
| DRILL 全表（01～12）已通；D-04 全关 |
| 镇岳 H2 书面已闭合（→ 21b）；玄武已接线（→ 21c） |
| K-03～K-05 取证绿 |

---

## 4. HANDOFF 要点（云舟 → 镇岳＋玄武）

| 项 | 内容 |
| --- | --- |
| **完成** | IMP-21a 短注落盘；同键扩展 `tool_unknown`／`late_tool_result`；与既有九值共存 |
| **环境变更** | example／Compose 注释列新取值；默认仍 `off`；**未**宣称 Settings 已扩枚举 |
| **验证** | 文档对照 OPS §4 F1-b＋H2 指针；**未**跑 drills／真机 |
| **监控** | 沿用 `drill_fault_scene`／`drill_id`；本波两 ID 见 §0.2 |
| **回滚** | 键置 `off` 重启；prod 永不挂接 |
| **风险** | 未知窗重派假绿；迟到路径误行使执行权；与 F1-a／F1-c 混勾 |
| **开放 Q** | 0（H2 字段终名属镇岳／阶段②既有账本，不新开） |
| **下一步** | **镇岳**写 IMP-21b（H2／SEC-3 书面）∥ **玄武**按本文＋21b 接线 IMP-21c |
