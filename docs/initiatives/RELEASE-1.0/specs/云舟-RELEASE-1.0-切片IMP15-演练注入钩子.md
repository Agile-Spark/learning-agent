# 云舟 · RELEASE-1.0 切片 IMP-15a · MAP 三行演练注入钩子

| 项目 | 内容 |
| --- | --- |
| 性质 | **进程内注入接线契约**（env + Settings 门禁建议）；**≠** 真机演练绿／YZ／AC-M6／Compose 全绿／DRILL 全表 |
| 权威期望 | [阶段② OPS／演练冻结](./云舟-RELEASE-1.0-阶段②-OPS与演练冻结.md) §2／§4（**DRILL-F7／F9／F1-c**）；方案 A §15.2-01／05／07 |
| 先例 | [切片6 演练注入钩子](./云舟-RELEASE-1.0-切片6-演练注入钩子.md) · `backend/app/core/redis_fault.py`（F2；**本键独立，禁合并冒充**） |
| 日期 | 2026-09-23 |
| 本档角色 | **云舟**＝开关／门禁／步骤表；**玄武**＝接线；**明镜**＝夹具／evidence |

> **红线：** 禁止整 Redis 停等与本三场景无关的冒充；禁止生产挂起钩子（对齐 R-OPS-09）；实现后亦**不得**宣称 YZ／Compose 真机绿。

---

## 0. 注入开关（建议键 · 待玄武接线）

### 0.1 一键多值

| 键 | 取值 | 语义（唯一） |
| --- | --- | --- |
| **`LA_DRILL_FAULT`** | `off`（默认） | 无注入 |
| | `accept_precommit` | **DRILL-F7／MAP-01**：受理短事务 **提交前** 强制失败 |
| | `help_reply` | **DRILL-F9／MAP-05**：Help 业务事实已提交后，**回复／解释**路径强制失败 |
| | `ckpt_write` | **DRILL-F1-c／MAP-07**：助手权威已提交后，**checkpoint 写**强制失败 |
| | （第二波） | **`accept_postcommit_lost`／`journal_write`／`worker_crash`**（MAP-02／08／04 · F8／F10／F1-a）→ 见 [切片 IMP-16](./云舟-RELEASE-1.0-切片IMP16-演练注入钩子.md)（同键扩展；禁双套） |
| | （第三波） | **`sse_disconnect`／`ckpt_incompat`／`stop_race`**（MAP-03／10／11 · F3／F11／F12）→ 见 [切片 IMP-17](./云舟-RELEASE-1.0-切片IMP17-演练注入钩子.md)（同键扩展；禁双套） |
| | （MAP-06） | **`tool_unknown`／`late_tool_result`**（F1-b／SEC-3）→ 见 [切片 IMP-21](./云舟-RELEASE-1.0-切片IMP21-MAP06-演练注入钩子.md)（同键扩展；禁双套；∪ H2） |

| 约定 | 说明 |
| --- | --- |
| Settings 字段建议名 | `la_drill_fault`（与 `LA_DRILL_*` 同族） |
| 唯一 helper 建议 | `backend/app/core/drill_fault.py`（或等价单模块）；**禁**另造第二套开关；**禁**复用／改写 `LA_DRILL_REDIS_FAULT` |
| 与 F2 正交 | `LA_DRILL_REDIS_FAULT` 只管 N／S；本键只管 MAP 场景；同时非 `off` 时行为以各场景步骤表为准，禁止混勾 F2a／F2b |
| Compose／example | 默认 `off`；注释指向本文＋IMP-16／17／21；**passthrough／Settings 校验由玄武落地** |
| 第二／三波／MAP-06 | 取值扩展与步骤表权威在 **IMP-16a／IMP-17a／IMP-21a**；本档门禁／观测／否决总则 **继承适用** |

### 0.2 `APP_ENV` 门禁（对齐 F2）

| `APP_ENV` | 非 `off` 行为 |
| --- | --- |
| `local`／`development`／`dev`／`test` | **挂接生效** |
| `production`／`prod` | **拒启**（Settings `ValidationError`；对齐 R-OPS-09） |
| `staging` 及其他 | **忽略**（effective=`off`）+ 警告日志；compose／staging example 默认 `off` |

解析句法建议：与 `redis_fault.normalize_drill_mode`／`resolve_effective_mode` 同形（`strict` 校验未知值；staging 忽略挂接）。测试可用 override helper（对标 `set_redis_fault_mode_for_tests`）。

### 0.3 观测标签（钉死建议名）

| 标签／字段 | 取值 | 用途 |
| --- | --- | --- |
| `drill_fault_scene` | `accept_precommit` \| `help_reply` \| `ckpt_write`（＋IMP-16：`accept_postcommit_lost` \| `journal_write` \| `worker_crash`；＋IMP-17：`sse_disconnect` \| `ckpt_incompat` \| `stop_race`；＋IMP-21：`tool_unknown` \| `late_tool_result`） | 当前武装场景（可刮取） |
| `drill_id` | `DRILL-F7` \| `DRILL-F9` \| `DRILL-F1-c`（＋IMP-16：`DRILL-F8` \| `DRILL-F10` \| `DRILL-F1-a`；＋IMP-17：`DRILL-F3` \| `DRILL-F11` \| `DRILL-F12`；＋IMP-21：`DRILL-F1-b` \| `DRILL-SEC-3`） | 与冻结交叉表对齐 |
| 指标建议 | `drill_fault_events_total{drill_fault_scene,drill_id,reason}` | 注入触发计数 |
| 启动武装日志 | `map_drill_fault_armed`（structured：scene + drill_id） | api／相关 worker lifespan 各一次 |

**禁止：** 用单一 `fault`／`crash` 标签冒充三场景；禁止无标签却勾选 MAP 行。

### 0.4 否决总则

| 否决 | 说明 |
| --- | --- |
| prod 挂接 | 非 `off` 仍能启动 → 门禁失败 |
| 半写入假绿 | F7：半写入残留却返回受理成功 |
| 双写求助 | F9：重试重复提交 Help 业务副作用 |
| 二次 Commit | F1-c：ckpt 失败后再次生成／提交助手权威 |
| 无关冒充 | 停 Redis／杀整 worker 冒充本三场景；与 F2／F6 混勾 |
| 宣称过度 | 本档或接线单测绿 ≠ YZ／Compose 真机／DRILL 全表绿 |

---

## 1. DRILL-F7／MAP-01 · `accept_precommit`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=accept_precommit`；local-like 重启 **api**（受理面） | Settings 挂接；武装日志 `drill_id=DRILL-F7` | staging／prod 误生效 |
| 2 | 注入点：**accept Run（或等价受理短事务）在 DB commit／flush 提交权威之前** 抛可观察失败 | 事务回滚；**无**半写入 Run／用户消息 | 残留半行却 HTTP 成功 |
| 3 | 同 `Idempotency-Key` 重试（钩子已关或第二次不注入） | **可重新受理成功**；无重复用户消息 | 新半写或键被脏状态永久占死却无明确失败 |
| 4 | 记录 | 时间线 + `drill_fault_scene=accept_precommit` + 幂等键（脱敏） | 无标签勾选 MAP-01 |

**玄武接线提示：** `modules/classroom/application/accept_run`（或 API 受理 UoW）commit 前呼叫 `is_accept_precommit_fault_active()`。

---

## 2. DRILL-F9／MAP-05 · `help_reply`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=help_reply`；重启受理／执行相关进程 | 武装 `drill_id=DRILL-F9` | 误伤「Help 提交本身」为失败（本场景要求 Help **已**提交） |
| 2 | 注入点：Help Command **业务事实已落库／已提交之后**；**回复／解释／后续生成**写路径强制失败 | Help 业务结果**保留**；失败可观察 | 回滚已提交的求助事实；或失败不可见 |
| 3 | 重试／补后续（同业务意图） | **不双写**求助事实；仅补解释／后续 | 重复 Help 副作用（双条求助、双提交 Command） |
| 4 | 记录 | `drill_fault_scene=help_reply` + Help／Command id（脱敏） | 用「整 Run 杀掉」冒充本行 |

**玄武接线提示：** Help 受理成功路径之后、回复／解释节点（application 或 teach graph 出口）挂接；**勿**把注入放在 Help 提交事务内部冒充「已提交」。

---

## 3. DRILL-F1-c／MAP-07 · `ckpt_write`

| 步 | 注入点／动作 | 期望 | 否决 |
| --- | --- | --- | --- |
| 1 | `LA_DRILL_FAULT=ckpt_write`；重启 **agent_worker**（及写 ckpt 的进程） | 武装 `drill_id=DRILL-F1-c` | 仅杀进程无权威优先证据却勾选 |
| 2 | 注入点：助手消息／Run **权威已提交成功之后**；**checkpoint／checkpointer 写**强制失败 | Run／消息权威保留；ckpt 失败可刮取 | 权威回滚冒充「未提交」；静默吞掉 ckpt 失败 |
| 3 | 恢复／重入／同 attempt 续跑 | **禁止二次生成／二次 Commit** 助手权威；业务级安全失败或明确暂停 | 再生成新助手消息／再 Commit |
| 4 | 记录 | `drill_fault_scene=ckpt_write` + run_id／attempt（脱敏） | 与 F1-a「只杀即失败」混勾 |

**玄武接线提示：** checkpointer／`AsyncPostgresSaver`（或现有 ckpt 写适配）在权威提交之后；对齐灵枢 IMP-13／14 短注中的写路径。

---

## 4. 角色与未宣称

| 谁 | 做什么 |
| --- | --- |
| **云舟（本档）** | env 语义、门禁、标签、三场景步骤／否决 |
| **玄武（IMP-15b）** | Settings + helper + accept／help／ckpt 路径挂接；单测可触发 |
| **明镜（IMP-15c）** | `tests/drills/` ≥3；MAP 对账／evidence INDEX |

| 本档 **不** 宣称 |
| --- |
| YZ-AC／AC-M6／Compose 真机绿 |
| DRILL 全表（01～12）已通 |
| K-03～K-05 取证绿 |
| 玄武未接线前「钩子已就绪」 |

---

## 5. HANDOFF 要点（云舟 → 玄武）

| 项 | 内容 |
| --- | --- |
| **完成** | IMP-15a 短注落盘；建议键 `LA_DRILL_FAULT`；三场景步骤表 |
| **环境变更** | example／注释可增 `LA_DRILL_FAULT=off`；**未**宣称 Settings 已接线 |
| **验证** | 文档对照；**未**跑 drills／真机 |
| **监控** | 建议 `drill_fault_scene`／`drill_id`／`drill_fault_events_total` |
| **回滚** | 键置 `off` 重启；prod 永不挂接 |
| **风险** | 注入点放错事务边界 → 假绿；钩子留生产 |
| **开放 Q** | 0 |
| **下一步** | 玄武按本文接线 IMP-15b |
