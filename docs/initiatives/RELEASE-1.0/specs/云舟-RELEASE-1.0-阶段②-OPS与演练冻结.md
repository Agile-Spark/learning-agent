# 云舟 · RELEASE-1.0 阶段② · OPS／演练编码前冻结声明

| 项目 | 内容 |
| --- | --- |
| 文档性质 | **阶段②专业前置 · 编码前冻结**（运维／演练包） |
| 作者 | 云舟（DevOps/SRE） |
| 日期 | 2026-09-23 |
| 触发 | 用户 **Q-02＝A**：先闭合阶段②，再调度玄武／织梦 |
| 前置权威 | [云舟 0.2 运行与迁移](./云舟-RELEASE-1.0-运行与迁移技术设计.md)；[一致性契约补丁](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)（H3／M6／M7／DRILL）；明镜 **COND-MJ-01～04**；穹顶 **C-TD-01／02** |
| 本文件**不**做 | 不宣称交付取证绿（K-03～K-05 真机仍待）；附录 A 为 IMP-2 落地短 runbook |

> **冻结效力：** 下文钉死的字段终名、DRILL 交叉表、M6-C 唯一策略、F1／F2a·b／F6／R1 期望终表、H1 夹具 ID、双开关配置键，自本文件落盘起为 **OPS／演练包编码前对照权威**。削弱或另起冲突期望 → 作废本冻结并重评。  
> **仍非：** 真机演练已跑；YZ-AC／OPS-C* 交付勾选。Compose 三入口骨架见附录 A（IMP-2）。

---

## 1. OPS-C1 字段终名表（H3 · AC-H3-01～04）

> 机制形状已在契约补丁／云舟 0.2 §3.1 闭合；本表钉死 **终名**，供玄武任务契约与明镜断言直接引用。

### 1.1 契约字段终名

| 终名 | 类型／形状（实施约束） | 用途／红线 |
| --- | --- | --- |
| `task_type` | string enum | `profile_model` \| `diagnosis_model` \| `curriculum_model` \| `classroom_run`（可增补，遗漏不得暗留 API 直调） |
| `idempotency_key` | string | 同业务意图去重；重试不双提交 |
| `owner_user_id` | string／UUID | 授权与 IDOR 边界 |
| `resource_id` | string | 业务资源 ID（课纲／画像／诊断／thread 等） |
| `input_snapshot_ref` | string（大对象引用） | **输入钉扎**；禁塞密钥；恢复不得改写「基于哪一版输入」 |
| `expected_resource_version` | string｜int（与域内单调版本对齐） | **提交前置**；语义对齐 `plan_version`／`business_version`；**终名即本字段名**（不再另设别名冒充） |
| `concurrency_policy` | string enum | 见 §1.3；队列可携带，执行在 Application |
| `timeout_seconds` | int | Worker 硬超时 |
| `attempt` | int | 与 Classroom 租约／attempt 模型对齐或子集 |
| `fencing_token` | string（可选） | 执行归属；不管业务版本 |
| `payload_ref` | string | 大对象业务库引用；**禁止**密钥进 payload |
| `apply_status` | string enum | **独立字段**，不塞进 `failure_code`；见 §1.2 |
| `failure_code` | string | 可刮取失败原因；与 `apply_status` 正交 |

### 1.2 `apply_status` 枚举终名（钉死）

| 值 | 含义 | 禁止 |
| --- | --- | --- |
| `applied` | Application CAS 成功，权威资源已更新 | 模型成功单独驱动写权威 |
| `not_applied` | 有模型／Worker 结果，但未写入权威（校验失败、超时未提交、拒写等） | 冒充业务成功 |
| `superseded` | 因版本陈旧／被更新任务取代而明确标记；**禁止**凭旧租约覆盖新版本 | 静默覆盖新 `expected_resource_version` |

### 1.3 `concurrency_policy` 与默认

| 值 | 含义 |
| --- | --- |
| `serial` | 同资源串行；前一未终态则拒新或排队（须可观察，不得冒充已受理成功） |
| `replace_inflight` | 新任务可取代在途（须 Application 明确取消／标 `superseded`） |
| **`conflict_reject`** | **本轮默认（钉死）**：同资源已有在途或版本不符 → **冲突拒绝**；不静默替换、不隐式串行冒充成功 |

默认冲突对外可映射既有语义码（如 `RUN_IN_FLIGHT`／资源版本不匹配）；HTTP／事件错误码终表仍由穹顶契约包收口，**运维断言键以本表字段名为准**。

### 1.4 职责分界（再确认）

- CAS／并发执行 ∈ **Application UoW**（玄武实现；穹顶形状）。  
- Worker **禁止**绕过 Application 直写权威业务表。  
- 云舟：契约字段、观测标签、演练 ID；**不**把业务规则写成队列实现细节。

**签字：** OPS-C1 字段终名 **可编码前冻结**（`AC-H3-01～04`）。

---

## 2. 方案 A §15.2 × DRILL 交叉表（COND-MJ-01 · C-TD-01）

> 原则：§15.2 **每一行**恰好映射到 **一个**主场景 ID（可含子场景）；**唯一期望**与方案 A「确定行为」及云舟 0.2 §7 一致；禁止另起冲突口径。

| # | 方案 A §15.2 情形 | 确定行为（摘要） | **DRILL 场景 ID** | 期望指针 | 状态 |
| --- | --- | --- | --- | --- | --- |
| 1 | 受理提交前 API 崩溃 | 同键重试；事务不存在则重新受理 | **DRILL-F7** | 幂等：无残留 Run／用户消息双写；同键可重新受理成功 | **本轮补 ID** |
| 2 | 受理提交后响应丢失 | 同键取回原 Run；不重复用户消息 | **DRILL-F8** | 同键返回原 `run_id`；消息条数不增 | **本轮补 ID** |
| 3 | SSE 断开／页面关闭 | Run 继续；重进快照 + journal | **DRILL-F3** | 游标／进度符合契约 | 已有（0.2） |
| 4 | worker 执行中崩溃 | 租约回收 → 新 attempt 业务级恢复 | **DRILL-F1-a**（证据不足子集 → **F1-d**） | F1-a 必须有恢复证据；禁「只杀即失败」冒充 | 已有 |
| 5 | Help 已提交，回复失败 | 保留求助业务结果；重试只补后续 | **DRILL-F9** | Help 业务事实不重复提交；仅补解释／后续 | **本轮补 ID** |
| 6 | 工具已派发，超时不知结果 | 对账中；按 execution token 查；不盲目重跑 | **DRILL-F1-b** | 与 H2／DRILL-SEC-3 交叉 | 已有 |
| 7 | 助手提交成功，checkpoint 写失败 | Run／消息权威优先；不再次生成／提交 | **DRILL-F1-c** | 无二次 Commit | 已有 |
| 8 | 增量日志写入失败 | 暂停／中止输出；不发无恢复依据裸片段 | **DRILL-F10** | 无权威裸片段续发；失败可观察 | **本轮补 ID** |
| 9 | Redis 不可用 | N：PG 补读续 Run；S：认证 fail-closed | **DRILL-F2a**（N）／**DRILL-F2b**（S）；整容器按 S，**禁**冒充 F2a | `AC-M6-N／S／ALL` | 已有 |
| 10 | checkpoint 数据不兼容 | 钉扎运行版本或业务级恢复；禁静默新图解旧 State | **DRILL-F11** | 不兼容 → 安全失败或业务级恢复；无静默续跑 | **本轮补 ID** |
| 11 | 用户停止与完成同时发生 | DB 锁／CAS 唯一结果；前端以终态事件为准 | **DRILL-F12** | 终态唯一；无双终态／脏写 | **本轮补 ID** |
| 12 | 账号删除开始 | 冻结新写 → 撤权 → 取消 → 阻旧 worker → 再清理 | **DRILL-F6**（竞态写）＋ **DRILL-F6b**（残留对账）＋ **DRILL-F6c**（清理序负向）；联签 **DRILL-SEC-1**／**SEC-1b** | H1／`AC-H1-*` | F6 已有；**F6b／F6c 本轮钉** |

### 2.1 补行场景唯一期望（编码前冻结）

| 场景 ID | 注入要点 | **唯一**期望 | 否决 |
| --- | --- | --- | --- |
| **DRILL-F7** | 受理短事务提交**前**杀 API | 同 `Idempotency-Key` 重试：无半写入则重新受理成功；无重复用户消息 | 半写入残留却返回成功 |
| **DRILL-F8** | 受理已提交、客户端未收到 202 | 同键取回原 Run；用户消息不双写 | 新 Run／新消息 |
| **DRILL-F9** | Help Command 已落库；后续回复／解释失败 | Help 业务结果保留；重试不重复 Help 提交 | 重复 Help 副作用 |
| **DRILL-F10** | journal／增量追加失败（注入写失败） | 停止向客户端发无依据裸片段；Run／草稿有明确失败或暂停态 | 继续流式裸片段进权威 |
| **DRILL-F11** | 加载不兼容 checkpoint／图版本 | 钉扎版本拒绝或业务级恢复入口；**禁止**静默用新图解释旧 State | 静默续跑旧 checkpoint |
| **DRILL-F12** | 近同时 `cancel` 与完成提交 | CAS／锁下唯一终态事件；前端以终态为准 | 双终态或取消后仍 Commit 新助手消息 |

**联测指针（非 §15.2 行但保留）：** F4 旧 worker fencing；F5 sandbox；F2c＝M6-C（§3）；R1／R2／R3；K1／K2；M1～M3。

**签字：** `AC-DRILL-F1`／C-TD-01／COND-MJ-01 交叉表 **可编码前冻结**（用例化与实测属明镜阶段②～③）。

---

## 3. M6-C 限流降级（C-TD-02 · COND-MJ-04 · AC-M6-C）

### 3.1 钉死唯一策略

| 项 | 终值 |
| --- | --- |
| **策略 ID** | **`degrade_local_token_bucket`** |
| **中文名** | 本地进程令牌桶降级 |
| **行为** | 当限流计数所依赖的 Redis **C** 域不可用／超时时：**不得**按「无限流」放行；改为各 API 进程内 **本地 token bucket**（保守默认配额，实施可配数值但不改策略 ID） |
| **明确不选** | `relax_unlimited`（放宽／静默无限流）— **禁止**；`reject_all_with_503` 作唯一策略 — 本轮不采用（易与 S 域 fail-closed 混淆，且放大可用性损伤） |

### 3.2 可观测标签（钉死）

| 标签／字段 | 取值 | 用途 |
| --- | --- | --- |
| `rate_limit_backend` | `redis` \| `local_degraded` \| `unavailable` | 当前限流后端 |
| `rate_limit_mode` | `enforce` \| `degraded_local` | 模式；**禁止**出现无标签的隐式 bypass |
| `redis_fault_domain` | `C` | 与 N／S 区分；**禁止**混成单一 `redis_down` 假绿 |
| 指标方向 | `rate_limit_degraded_total`；本地拒绝计数；（可选）本地放行计数 | 可刮取即可 |

**ready 纪律：** C 域降级 **不**单独把 API 打成 not-ready（与 S 分离）；S 失败仍 fail-closed。

### 3.3 建议 DRILL 行

| 场景 ID | 注入 | **唯一**期望 | 否决 |
| --- | --- | --- | --- |
| **DRILL-F2c** | 仅破坏限流 Redis 键／限流逻辑连接（**会话权威仍可用**；**不**停整 Redis 冒充） | 出现 `rate_limit_mode=degraded_local`（或等价刮取）；限流仍 **enforce**（本地桶）；业务可继续但受本地配额 | 无标签却「全放行」；或把 C 故障记成 F2a／F2b 通过 |

明镜负向：「静默无限流」须对 F2c 红灯。

**签字：** M6-C 策略＋标签＋DRILL-F2c **可编码前冻结**（`AC-M6-C`／C-TD-02／COND-MJ-04）。

---

## 4. F1／F2a·b／F6／R1 期望终表确认

下列与云舟 0.2 §7 一致，本文件 **确认可编码前冻结**（期望侧；实测取证仍属阶段③）。

| 场景 | 唯一期望（冻结句） | AC／对照 |
| --- | --- | --- |
| **DRILL-F1-a** | 租约回收 → 新 attempt **业务级恢复**；API 无模型直调 | `AC-DRILL-F1`；YZ-AC-04 |
| **DRILL-F1-b** | 对账中，不盲目重派 | 同上；∪ H2／SEC-3 |
| **DRILL-F1-c** | 权威消息与 Run 终态优先；不得再生成／再提交 | 同上 |
| **DRILL-F1-d** | 证据不足 → **明确失败**（唯一可走安全失败子集） | 同上 |
| **DRILL-F2a** | 仅 N：PG 补读；Run 继续；SSE 可恢复 | `AC-M6-N` |
| **DRILL-F2b** | S（或整 Redis 按 S）：fail-closed；ready not-ready／受理失败可见 | `AC-M6-S`／`ALL` |
| **DRILL-F6** | 冻检已过、写未提交 → 触发删除冻结 → 释放后 **无用户内容重建**；拒写可刮取；**禁**生产挂起钩子（R-OPS-09） | `AC-H1-03`；∪ SEC-1 |
| **DRILL-R1** | 关双开关后：已有 v2 thread 新 Run／Help／依赖入队 **拒绝**；在途排空或明确取消；禁旧引擎回流 | `AC-M7-01～03` |

**否决总则：** 停整 Redis 冒充 F2a；仅关新 thread 假排空；F1 无 F1-a 恢复证据勾选可恢复；F6 注入钩子留生产。

**签字：** F1／F2a·b／F6／R1 期望终表 **确认可编码前冻结**。

---

## 5. H1 对账夹具与清理序（COND-MJ-02／03）

### 5.1 残留 checkpoint 对账 — **DRILL-F6b**（COND-MJ-02）

| 项 | 钉死 |
| --- | --- |
| **主场景 ID（OPS）** | **`DRILL-F6b`** |
| **镇岳联签别名** | **`DRILL-SEC-1b`**（**同一夹具**；禁止另写冲突期望） |
| **覆盖缺口** | F6 仅「检冻已过、写未提交」竞态；**不**覆盖「业务已冻而 runtime **残留／新建** checkpoint」 |
| **注入** | 主体已 `deletion_frozen`（或等价）；`langgraph_runtime` 仍有该主体命名空间下 **残留** checkpoint，或旧 worker 试图 **新建** checkpoint |
| **唯一期望** | 对账夹具 **检出**残留／非法新建；该类 checkpoint **不得**作为合法恢复源；无用户内容经此路径重建；拒写／对账结果可观察（对齐 `AC-H1-02`、RR-SEC-8） |
| **记录** | 时间线 + 主体 ID + checkpoint 命名空间抽检（脱敏）+ 指标／日志 |

### 5.2 H1-04 清理序负向 — **DRILL-F6c**（COND-MJ-03）

| 项 | 钉死 |
| --- | --- |
| **场景 ID** | **`DRILL-F6c`** |
| **对照** | `AC-H1-04`：物理清理晚于禁回写窗；清理前不得撤冻 |

**负向步骤大纲（编码前冻结；明镜可直接用例化）：**

1. **准备：** 可删测试主体；确认写屏障／tombstone 机制可用。  
2. **置冻：** 删除开始 → 冻结／tombstone + 版本 bump → 确认业务／journal／draft／checkpoint 写路径拒绝。  
3. **负向 A（过早撤冻）：** 在禁回写窗未结束、物理清理未完成时，尝试撤冻或缩短窗 → **必须失败或审计拒绝**；写屏障仍在。  
4. **负向 B（清理前当已完成）：** 宣称「删除完成」但物理行仍在且已撤冻 → **否决**；不得勾选 H1-04。  
5. **正向序（对照）：** 禁回写窗内保持冻结 → 再物理清理 → tombstone 按策略保留并可继续拒写晚到。  
6. **记录：** 步骤时间戳、冻／清／tombstone 状态、负向拒绝证据；与镇岳 P5／删除 runbook 交叉。

**运维 runbook 句（OPS）：** 删除作业 **禁止**「先清库再补冻」；顺序固定为 **冻 → 撤权／取消 → 拒写生效 →（窗满）→ 物理清理**。

**签字：** F6b／F6c（COND-MJ-02／03）**可编码前冻结**；联签与实测仍须镇岳／明镜。

---

## 6. 双开关配置键建议名（M7 · AC-M7-01）

逻辑名已在契约补丁／云舟 0.2 钉死；本表钉死 **配置键建议名**（环境变量优先；等价嵌套配置须同义映射，禁止第三套语义名）。

| 逻辑名 | 建议环境变量键 | 类型 | 默认（local／类 staging） | 关断效果 |
| --- | --- | --- | --- | --- |
| `admit_new_v2_thread` | **`LA_ADMIT_NEW_V2_THREAD`** | bool（`true`／`false`） | `true` | 拒绝新建 v2 thread |
| `admit_new_execution_commands` | **`LA_ADMIT_NEW_EXECUTION_COMMANDS`** | bool | `true` | 拒绝已有 thread 新 Run／Help／依赖入队等执行类命令 |

| 约定 | 说明 |
| --- | --- |
| 独立可操作 | 两键互不隐含；排空模式 = 至少 `LA_ADMIT_NEW_EXECUTION_COMMANDS=false`（通常同时关 thread 准入） |
| 观测 | 拒收计数须带开关名标签（如 `admit_gate=v2_thread|execution_commands`） |
| 嵌套配置等价 | 若用文件／远程配置，键路径建议 `classroom.admit_new_v2_thread`／`classroom.admit_new_execution_commands`，与 env **同语义** |
| 拒绝错误码 | 由穹顶契约终表收口；运维断言「明确拒绝 + 可刮取」，不在本文件另起码表 |

**签字：** 双开关配置键建议名 **可编码前冻结**；DRILL-R1 继续作负向取证权威。

---

## 7. 与 COND／C-TD 闭合对照

| 条件 ID | 本文件闭合点 | 结论 |
| --- | --- | --- |
| COND-MJ-01／C-TD-01 | §2 交叉表 + F7～F12 | **云舟侧闭合**（明镜用例化待跟） |
| COND-MJ-02 | §5.1 DRILL-F6b／SEC-1b | **云舟侧闭合**（镇岳联签待跟） |
| COND-MJ-03 | §5.2 DRILL-F6c 大纲 | **云舟侧闭合**（镇岳 P5／明镜待跟） |
| COND-MJ-04／C-TD-02 | §3 `degrade_local_token_bucket` + F2c | **云舟侧闭合** |
| OPS-C1 终名 | §1 | **闭合** |
| F1／F2a·b／F6／R1 | §4 | **确认冻结** |
| 双开关键名 | §6 | **闭合** |

---

## 8. 版本与权威指针

| 文档 | 关系 |
| --- | --- |
| [云舟-RELEASE-1.0-运行与迁移技术设计.md](./云舟-RELEASE-1.0-运行与迁移技术设计.md) **0.2** | 机制与期望正文；本文件为其 **阶段②冻结附件** |
| 本文件 | OPS／演练 **编码前终名与补行 ID** 权威；冲突时以本文件终名／交叉表为准，机制不变量仍以契约补丁为准 |

---

## 9. HANDOFF 要点（云舟 → 北辰／明镜／镇岳）

| 项 | 内容 |
| --- | --- |
| **完成** | 落盘本冻结声明：OPS-C1 终名、§15.2×DRILL、M6-C 唯一策略、F1／F2／F6／R1 确认、F6b／F6c、双开关键名 |
| **环境／发布变更** | **无**落地变更（设计冻结 only） |
| **验证** | 文档对照；**未**跑真机演练 |
| **监控告警** | 增补标签：`rate_limit_*`、`redis_fault_domain=C`、`apply_status`、双开关拒收；pager 仍外置 |
| **回滚路径** | 关 `LA_ADMIT_*` 双键 + 排空；禁密钥回灌；禁旧引擎回流 |
| **风险** | F6／F6b 注入点误留生产（R-OPS-09）；交叉表补行未用例化即勾选 YZ-AC-04 → 假绿 |
| **开放 Q-ID** | 无（Q-02 已决 A） |
| **下一角色** | 北辰汇总阶段②；明镜用例化 COND-MJ-01～04；镇岳联签 F6b＝SEC-1b／F6c |
| **下一步唯一动作** | 北辰收齐各角色阶段②冻结物 → **另请用户确认编码准入**（禁止提前调度玄武／织梦业务编码） |

---

## 附录 A · IMP-2 三进程／L1 密钥 runbook（≤30 行）

| 项 | 命令／约定 |
| --- | --- |
| 仅 API | `docker compose up -d api`（默认不启 worker） |
| 三进程 | `docker compose --profile workers up -d` |
| 单轨 worker | `--profile agent_worker` 或 `--profile sandbox_worker` |
| 入口模块 | `app.entrypoints.api`／`agent_worker`／`sandbox_worker` |
| `SERVICE_NAME` | 分轨钉死：`api`／`agent_worker`／`sandbox_worker` |
| L1 注入 | `MODEL_*` → 仅 agent；`E2B_*` → 仅 sandbox；**api 禁止** |
| K-02 | `SERVICE_NAME=api` 且非占位模型／沙箱钥 → **启动失败** |
| 宿主 API | `SERVICE_NAME=api`；本机 `.env` 须清空或占位 `MODEL_API_KEY`／`E2B_API_KEY` |
| 双开关（开发默认开） | `LA_ADMIT_NEW_V2_THREAD`／`LA_ADMIT_NEW_EXECUTION_COMMANDS` |
| **生产回滚关法** | 两键均 `false` → 拒新 thread／新执行命令 → 排空或取消在途（DRILL-R1）；**不**开灰度、**不**把模型钥灌回 api |
| 演练注入钩子（IMP-7b） | `LA_DRILL_REDIS_FAULT=off\|notify\|session`；步骤见 [切片6 演练注入钩子](./云舟-RELEASE-1.0-切片6-演练注入钩子.md)；**禁**整 Redis 停冒充 F2a |
| 退役 | `app.workers.runner`／单 `worker` 服务已弃用（exit 2） |

