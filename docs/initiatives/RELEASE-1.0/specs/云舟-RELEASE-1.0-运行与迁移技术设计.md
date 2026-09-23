# 云舟 · RELEASE-1.0 运行与迁移技术设计

| 项目 | 内容 |
| --- | --- |
| 文档性质 | **运维侧技术设计**（交付级；阶段 ①） |
| 作者 | 云舟（DevOps/SRE） |
| 日期 | 2026-09-23 |
| 版本 | **0.2**（机制正文）＋ **阶段②冻结附件**（2026-09-23） |
| 前置 | 需求评审已通过；闭合清单以 [北辰-需求评审结果](../reviews/北辰-RELEASE-1.0-需求评审结果.md) + [临时整改建议 L1～L4 / OPS-C*](../reviews/临时-改稿二次评审有条件同意整改建议.md) 为准 |
| 一致性契约 | **须对齐** [穹顶-RELEASE-1.0-跨文档一致性契约补丁](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)（H1／H3／M6／M7 与验收 DRILL 不变量；主设计文首引用同效力） |
| 阶段②冻结 | **[云舟-RELEASE-1.0-阶段②-OPS与演练冻结](./云舟-RELEASE-1.0-阶段②-OPS与演练冻结.md)** — OPS-C1 字段终名、§15.2×DRILL 交叉表（含 F7～F12／F2c／F6b／F6c）、M6-C=`degrade_local_token_bucket`、双开关配置键；**终名／补行 ID 以该附件为准** |
| 关联规格 | [Classroom Agent 架构](./Classroom-Agent-技术架构重设计-LangGraph与运行时Harness.md) §3 / §13–17 / §20；[模块化与依赖隔离](./项目代码模块化与依赖隔离方案.md) `entrypoints/` |
| 基线对照 | [04-部署可靠性](../../../baseline/architecture/04-部署可靠性与测试设计.md)；[T0.3 可观测骨架](../../../baseline/ops/T0.3-可观测性骨架.md) |
| 本文件**不**做 | 不写业务代码；不改 Compose/CI 落地（实施另开）；不回写 baseline；不打开对外灰度 / 生产托管选型；不定 pager 数值 SLO |

> **冻结门禁（本专文）：** **OPS-C1** 契约字段集、**DRILL-F1** 故障点唯一期望、**DRILL-F2a／F2b** Redis 双故障域、**DRILL-R1** 双开关＋排空负向、以及 **DRILL-F6** 删除写屏障夹具，须按本文 **0.2** 修订闭合后，方可对该包宣称「编码前冻结」。未修订口径不得签字；不得以 0.1 笼统「接管或失败」／「整 Redis 宕仍继续」冒充已钉死。

---

## 0. 设计目标与边界

### 0.1 一句话目标

在 **local / 类 staging Compose** 内交付可重复验证的运行拓扑：**同镜像三入口**（`api` / `agent_worker` / `sandbox_worker`）+ **按 L1 的密钥注入** + **Classroom 范围双轨迁移与 `engine_version` 钉扎** + **旧路径退役 runbook** + **分服务观测与故障/回滚演练矩阵**，使 YZ-AC-01～09 与 OPS-C1～C4 可勾选，且**禁止**以「密钥灌回 API」或「仅三进程能启动」冒充打透。

### 0.2 本轮 In / Out

| In（交付验收） | Out（本轮不承诺） |
| --- | --- |
| 三入口可独立启停；密钥矩阵按 L1 | K8s / 托管平台选型；生产 IdP |
| 业务库 + `langgraph_runtime` 双轨迁移 runbook 与一次演练 | 对外公开灰度；pager 阈值冻结 |
| Classroom `engine_version` 钉扎、排空、扩展式迁移 | 全站 Agent 平台迁移（O6） |
| 旧 API 直调模型 / BackgroundTasks 课堂写入口退役证据 | 把依赖业务改造成自主教学 Agent |
| 观测可区分 service / 队列 / 积压；演练有记录 | 观测后端 SaaS 选型签字 |
| 依赖模型任务（画像/诊断/课纲）走 Agent Worker 契约 | 生产级 RPO/RTO 对外承诺；**整 Redis 宕机仍可认证并继续受理** |

### 0.3 冻结 vs 取证（§0.3 纪律）

| 类别 | 本设计闭合内容 | 关闭窗口 |
| --- | --- | --- |
| **编码前冻结** | OPS-C1 任务契约字段集（含 `input_snapshot_ref`／`expected_resource_version`／并发默认／`apply_status`）；OPS-C2 注入矩阵与判定式；`engine_version` 状态机与**双准入开关**／排空条件；演练场景 ID 与**唯一**期望结果（含 F1／F2a／F2b／F6／R1） | 相关实现编码前；**须完成 0.2 修订** |
| **交付取证** | 真机密钥断言、杀 Worker 无 API 兜底、迁移/演练记录、指标可刮取截图或 scrape 摘要 | 合并／交付签字前 |
| **外置** | 告警 pager、对外 SLO 数值、备份 RPO/RTO 对外签字；会话权威迁出 Redis 的持久化另案 | 发布 / 灰度门禁或另开 initiative |

---

## 1. 三入口 Compose 拓扑

### 1.1 目标拓扑

```text
[Next.js Web] ──同源代理──► [api] ──短事务/鉴权/受理/SSE──► PostgreSQL（权威）
                              │                              Redis.notify（可丢唤醒）
                              │                              Redis.session（会话/撤销权威）
                              │ 入队 / 唤醒
                              ▼
                    [agent_worker] ──模型网关 / Classroom 图 / 依赖模型任务──► 模型供应商
                              │
                              │（练习结果走既有业务；代码执行不经 Agent）
                              ▼
                    [sandbox_worker] ──隔离执行──► 沙箱供应商
```

| 进程 | `SERVICE_NAME` / OTel `service.name` | 职责 | 就绪语义 |
| --- | --- | --- | --- |
| `api` | `api` / `learningagent-api` | 短事务、鉴权、命令受理、快照、SSE 读 journal；**禁止**长时间图循环与模型直调 | HTTP `/health/live` + `/health/ready`：**`redis_session` 不可用 → not-ready（fail-closed）**；`redis_notify` 不可用 **不**单独强制 not-ready（见 §4.4） |
| `agent_worker` | `agent_worker` / `learningagent-agent-worker` | Classroom Run 编排 + 纳入范围的依赖模型任务；持**模型**凭据 | 进程存活 + 租约心跳 / 领取循环可观测；**不强制**与 API 同路径 HTTP ready；重验会话／撤销失败 → 受保护动作失败可见 |
| `sandbox_worker` | `sandbox_worker` / `learningagent-sandbox-worker` | Playground / 隔离执行；持**沙箱**凭据 | 同上（按沙箱队列领取） |

**Redis 双轨命名（运维口径，钉死）：**

| 逻辑轨 | 用途 | 故障语义 |
| --- | --- | --- |
| `redis_notify` | 调度唤醒、SSE「有新 seq」通知、可丢缓存加速 | 可丢；回退 **PG 补读**；**不**因此拒收一切已鉴权 Run |
| `redis_session` | 会话存储／撤销权威（及同类安全权威） | **fail-closed**；API ready 失败；**禁止**靠旧 Grant／放宽 readiness 绕过认证 |
| （可选）限流缓存 | 速率限制计数等 | **`degrade_local_token_bucket`**（阶段②冻结）；不得冒充会话权威；禁静默无限流 |

本轮**不**承诺：停掉整容器 Redis 后仍可认证并正常受理。若未来要求该能力，须外置「会话／撤销权威持久化」另案，不得在本设计假绿。

### 1.2 制品与启动约定（L1 对齐）

| 约定 | 说明 |
| --- | --- |
| **同镜像异 CMD** | 一份后端 runtime 镜像；三条入口对应模块化 `entrypoints/{api,agent_worker,sandbox_worker}`（或等价 bootstrap 入口） |
| **允许共享依赖包** | 镜像文件系统可含模型 SDK；**不**要求 API 独立无 SDK 镜像 |
| **禁止烘焙凭据** | Dockerfile / 镜像层 / 默认 env 模板不得写入真实 `MODEL_*` / 沙箱 Token；凭据仅运行时注入 |
| **独立启停** | Compose 中三服务可分别 `up`/`stop`/`scale`；杀其一不得迫使另外两者「为恢复功能」改变密钥矩阵 |
| **现状债** | 当前仓库根 Compose 仍为 `api` + 单 worker 形态——实施期对齐为目标拓扑；**对齐完成前不得宣称生产拓扑就绪** |

### 1.3 Compose / 环境分层（设计意图）

| 层 | 用途 | 本轮要求 |
| --- | --- | --- |
| 本地默认 | 开发 / 狗粮 | 三入口可起；密钥来自本机 `.env` 或 Compose secrets（gitignore）；Web 可仍宿主进程 |
| 类 staging 示例 | 交付演练与多副本冒烟 | 显式三入口 + 按进程 secret 挂载；可模拟 API×N / Worker×M |
| 生产 | Out | 不在本设计选定 |

**环境差异原则：** 仅注入面、副本数、`APP_ENV`、日志级别可变；**不得**在「local 例外」下让 `api` 持模型钥却仍勾选 YZ-AC-01。

### 1.4 扩缩信号（交付最小集）

| 轨 | 扩缩信号（可刮取即可，阈值后置） |
| --- | --- |
| Agent | 队列积压、领取延迟、租约接管率、依赖任务 vs Classroom Run 分队列深度（见 §3） |
| Sandbox | 排队深度、执行失败率、超时率 |
| API | SSE 连接数、受理延迟、5xx |

Agent 与 Sandbox **禁止**绑死 1:1 副本比。

---

## 2. L1 密钥注入矩阵

### 2.1 终态矩阵（不可由实现改写）

| 密钥 / 敏感配置类 | `api` | `agent_worker` | `sandbox_worker` | `web` / 浏览器 |
| --- | --- | --- | --- | --- |
| 模型供应商凭据（如 `MODEL_API_KEY` 及等价） | **禁止挂载** | **唯一允许** | 禁止 | 禁止 |
| 沙箱供应商凭据 | 禁止 | 禁止 | **唯一允许** | 禁止 |
| 业务库 / Redis 连接 | 允许 | 允许（按最小权限） | 允许（按最小权限） | 禁止直连 |
| 会话 / 鉴权密钥 | 允许 | 仅当任务确需校验会话时最小化 | 否 | 仅 Cookie / 公开配置 |
| 队列消息 / journal 载荷 | **不得**携带原始供应商密钥 | 同左 | 同左 | — |

### 2.2 L1 四条验收判据（OPS-C2）

1. **禁烘焙**：镜像层与仓库无真实凭据；CI 或发布前扫描可证明「模板为空 / 占位」。
2. **凭据仅 Worker**：运行中 `api` 进程环境无模型供应商 secret；`sandbox_worker` 无模型钥；`agent_worker` 无沙箱钥（除非未来明确共址——本轮**不做**）。
3. **禁 API 装配与兜底**：`api` bootstrap **不**创建模型客户端、**不**在 Worker 失败时本地直调模型；杀 `agent_worker` 后依赖路径须失败可见或按契约重试入队，**不得** API 出站调模型。
4. **同镜像允许含 SDK**：验收报告分栏写清「制品可含 SDK」vs「进程不得持钥／不得直调」，避免 SBOM「含 SDK」被误读为密钥面未隔离。

### 2.3 取证方法（交付）

| 检查 | 方法 | 通过标准 |
| --- | --- | --- |
| K-01 注入面 | 对三容器 `env` / secrets 挂载表抽检（脱敏记录：仅键名有无） | 模型钥键仅出现在 `agent_worker` |
| K-02 启动断言 | 启动脚本或 CI job：若 `SERVICE_NAME=api` 且检测到模型钥 → **失败退出** | 门禁红则不得合并「密钥矩阵完成」宣称 |
| K-03 调用观测 | 触发画像/诊断/课纲/课堂主路径；仅 `agent_worker` 出现模型出站 / 调用指标 | `api` 无对应出站 |
| K-04 杀 Worker | 停 `agent_worker` 后重复主路径 | API **无**模型直调；业务按契约失败或排队，不假成功 |
| K-05 Web / 脚本 | 检查前端 `NEXT_PUBLIC_*` 与旁路脚本 | 无模型/沙箱密钥 |

**否决：** API 侧仍存在模型相关 env 却功能「暂能跑」→ **YZ-AC-01 未通过**。

---

## 3. OPS-C* 闭合设计

### 3.1 OPS-C1 · 依赖模型任务契约（编码前冻结 · 0.2）

纳入本轮调用链改造的任务类型（清单可增补，**遗漏不得暗留 API 直调**）：

| 任务类型（建议 ID） | 业务入口 | 入队方 | 执行方 | 结果回传 | 业务提交边界 |
| --- | --- | --- | --- | --- | --- |
| `profile_model` | 画像对话 / 生成 | `api` 受理后入队 | `agent_worker` | 结果经 Application 提交 | 仅 Application UoW 内 CAS 成功后落权威；幂等键防双写 |
| `diagnosis_model` | 诊断 | 同上 | 同上 | 同上 | 同上 |
| `curriculum_model` | 课纲生成 / 自然语言优化 | 同上 | 同上 | 同上 | 对齐既有 `plan_version` 语义；见下表 |
| `classroom_run` | Classroom v2 Run | Run Control | 同上 | journal + 业务提交 | 受 Run 状态机 / 预算约束；回滚排空时受 `admit_new_execution_commands` 约束 |

**契约必含字段（冻结集 · 0.2）：**

| 字段 | 用途 |
| --- | --- |
| `task_type` | 与上表枚举一致；观测与路由 |
| `idempotency_key` | 同业务意图去重；重试不双提交 |
| `owner_user_id` / 资源 ID | 授权与 IDOR 边界（镇岳 P* 仍适用） |
| `input_snapshot_ref` | **输入钉扎**：业务资源 ID + 发起时输入版本／快照引用；恢复不得改写「基于哪一版输入」 |
| `expected_resource_version` | **提交前置**：与现网 `plan_version`／`business_version`（或域内等价物）对齐；队列可携带，**最终写回只在 Application UoW 内 CAS** |
| `concurrency_policy` | 同资源并发策略指针（见下默认）；细则属 Application |
| `timeout_seconds` | Worker 硬超时；超时 → 明确失败终态 |
| `attempt` / `fencing` 相关 | 与 Classroom 租约模型对齐或子集（管**执行归属**，不管业务版本） |
| `payload_ref` | 大对象存业务库引用，**禁止**把密钥塞进 payload |
| `apply_status` | **独立字段**（钉死，不塞进 `failure_code`）：模型调用成功 ≠ 已应用；取值见下 |
| `failure_code` | 可刮取失败原因（限流/缺钥/超时/校验失败/版本冲突等） |

**`apply_status` 枚举（钉死）：**

| 值 | 含义 |
| --- | --- |
| `applied` | Application CAS 成功，权威资源已更新 |
| `not_applied` | 模型或 Worker 侧有结果，但未写入权威（含校验失败、超时未提交等） |
| `superseded` | 结果因版本陈旧／被更新任务取代而明确标记为已取代，**禁止**凭租约合法覆盖新版本 |

**同资源并发策略（本轮钉死默认）：**

| 枚举 | 含义 |
| --- | --- |
| `serial` | 同资源串行；前一未终态则拒新入队或排队 |
| `replace_inflight` | 新任务可取代在途（须 Application 明确取消／标记 superseded） |
| **`conflict_reject`（本轮默认）** | 同资源已有在途或版本不符 → **冲突拒绝**；不静默覆盖 |

> 默认选 **`conflict_reject`**：避免异步迁移窗口用旧课纲优化覆盖已确认 `plan_version`。Application 可按任务类型表配置例外，但**默认不得静默改写**。运维只冻结钩子与可观测，**不**把业务规则写成队列实现细节。

**职责分界（一致性契约 H3 · 钉死）：**

- **云舟 OPS-C1**：冻结契约字段、观测标签、失败／应用态可刮取、演练 ID。
- **提交 CAS／并发策略执行 = Application（玄武实现；穹顶定形状）**；须在同一业务事务内校验 `expected_resource_version`、资源状态与当前任务身份。
- **Worker 禁止**绕过 Application **直写**课纲／画像／诊断等权威业务表；模型成功不得单独驱动权威写回。

**共池策略（本设计钉死默认）：**

- **默认：共 Agent Worker 进程池，逻辑分队列**（`queue=classroom_run` vs `queue=dependency_model`）。
- 观测必须能刮取两队列各自积压；容量冒烟发现依赖任务拖死教学时，允许实施期改为物理分队列，**不**改变密钥矩阵与契约字段。
- **不**为本轮引入第二套教学 Dial / 多图值班语义。
- 回滚若针对整条 Worker 调用链：依赖任务入队受同一 `admit_new_execution_commands` 约束（见 §4.4）。

**失败终态：** 超时、Worker 不可用、模型不可用、版本冲突（`not_applied`／`superseded`）→ 业务侧明确失败或可重试态；**禁止** Fake 冒充教学/课纲成功；**禁止** API 本地兜底调模型；**禁止**「模型调用成功」冒充已应用。

### 3.2 OPS-C2 · 密钥注入（见 §2）

设计冻结：矩阵 + L1 判据 + K-01～K-05。交付取证随实现。

### 3.3 OPS-C3 · 观测分轨（见 §6）

依赖模型任务与 Classroom Run 在 `service`、`task_type` / `queue`、积压、超限、`failure_code`、`apply_status` 维度可区分；与 YZ-AC-06 一并验收。

### 3.4 OPS-C4 · 旧 API 直调退役 runbook（见 §5）

**完成态定义：** 旧直调路径停用 + 主路径观测仅 Worker；**不是**临时把模型密钥加回 `api`。

**回滚完成态定义：** **双开关**停新 thread／停新执行命令 + 排空或明确取消；**不是**密钥回灌 API；**不是**仅「无新 v2 thread」却允许存量 thread 持续投喂 Worker。

---

## 4. 双轨持久化与 `engine_version` 迁移

### 4.1 双轨对象与顺序（YZ-AC-02 / YZ-56-R2）

| 轨 | 对象 | 运维约束 |
| --- | --- | --- |
| 业务轨 | Alembic（或等价）业务 schema：Run / attempt / action / approval / journal 等 | 应用角色跑迁移；失败 **中止发布** |
| 运行时轨 | `langgraph_runtime.*`（AsyncPostgresSaver 等） | **独立 schema**；**独立连接池与上限**；初始化/升级步骤与业务轨**顺序钉死**；应用角色**不得**混用 DDL 超级权限习惯 |
| Redis · notify | 通知加速 | 可丢；不进权威备份清单；恢复演练见 **DRILL-F2a** |
| Redis · session | 会话／撤销权威 | **不可**按「可丢通知」对待；演练见 **DRILL-F2b**；本轮不承诺整 Redis 宕仍认证 |
| Checkpointer 池 | 与业务池隔离 | 池耗尽不得互相拖死；扩 API/Worker 时分别核算 |

**建议执行顺序（冻结）：**

1. 备份窗口声明（对象清单见下）→  
2. 业务迁移 forward（失败则停）→  
3. `langgraph_runtime` 初始化/升级（失败则停，不继续切流量）→  
4. 启动三入口（密钥矩阵断言）→  
5. 冒烟：健康检查 + 一条依赖任务 + 一条 Classroom 受理。

**备份 / 删除对象清单（交付最小）：** 业务库关键表、`classroom_event_journal`、`langgraph_runtime`、draft/trace 索引；data_rights 作业须覆盖上述。供应商侧不可宣称即时清空。

### 4.2 `engine_version` 钉扎（YZ-AC-03 / UAT-AE-02）

| 规则 | 说明 |
| --- | --- |
| 粒度 | **thread 级** `engine_version`（如 `v1_legacy` / `v2_harness`） |
| 互斥写 | 同一 thread **不得**同时被旧、新执行引擎写入 |
| 新 thread | 受 **`admit_new_v2_thread`** 控制；紧急可关停新准入 |
| 新执行命令 | 受 **`admit_new_execution_commands`** 控制：已有 thread 上的新 Run／Help／依赖模型任务入队等；**关此开关 = 排空模式前置** |
| 存量迁移 | 冻结该 thread 新命令 → 等待旧 Run 排空 → 规范化历史为 Parts / 水位 → 切换 `engine_version` → 仅新引擎受理 |
| Checkpoint | **不**转换旧自研 checkpoint；新 Run 从已确认业务事实启动 |
| 影子 | 允许只读影子比较；禁用副作用与用户可见输出 |

**双开关（M7 · 钉死）：**

| 开关 | 关断效果 | 仍允许 |
| --- | --- | --- |
| `admit_new_v2_thread` | 拒绝创建新的 v2 thread | 读、已有 thread 上的命令（若执行开关仍开） |
| `admit_new_execution_commands` | 拒绝已有 thread 新 Run／Help／重试入队／依赖模型任务新入队 | 读快照／journal、取消、必要对账；已受理在途按排空策略 |

二者可独立操作；**排空模式** = 至少关闭 `admit_new_execution_commands`（通常同时关 `admit_new_v2_thread`）。

### 4.3 迁移切片与运维门禁映射

| 切片 | 运维交付 | 关联验收 |
| --- | --- | --- |
| A | 三入口 + v2 受理/取消 + 双轨迁移冒烟 | YZ-AC-01/02 |
| B | 模型调用仅 Worker；成本/超时可观测 | YZ-AC-08/09、OPS-C3 |
| C | fencing / 租约 / 断线恢复故障注入 | YZ-AC-04 |
| D | 类 staging SSE / 多副本冒烟 | YZ-AC-06 有条件 |
| E | 存量排空、`engine_version` 收敛、**停用旧执行入口**、回滚演练 | YZ-AC-03/05、OPS-C4 |

### 4.4 回滚与 Redis 故障域（YZ-AC-05 · M6／M7）

#### 4.4.1 应用／引擎回滚

| 触发 | 允许动作 | 禁止 |
| --- | --- | --- |
| v2 / Worker 缺陷 | **关双开关** → **排空模式**（在途排空至终态 **或** 明确取消，策略实施时二选一写清） | 仅关新 thread 却放任存量持续投喂；含新审批/动作的 thread 交回旧引擎（含 BackgroundTasks） |
| 应用回滚 | 部署上一制品；保留向前兼容 schema | 依赖自动 down 迁移作唯一手段 |
| 密钥/调用链问题 | 修 Worker / 契约；排空失败任务 | **把模型钥灌回 API** 并勾选完成 |

**排空模式操作定义：**

1. 关闭 `admit_new_v2_thread` 与 `admit_new_execution_commands`。  
2. 拒绝已有 v2 thread 上的新 Run／Help／依赖入队（**负向断言**，见 DRILL-R1）。  
3. 允许读、取消、必要对账。  
4. 已受理 Run／依赖任务：排空至明确终态，或按策略明确取消；禁止无限等待无记录。

#### 4.4.2 Redis 双轨故障（对齐方案 A §15.2）

| 故障域 | 注入含义 | 允许／期望 | 禁止 |
| --- | --- | --- | --- |
| **N · `redis_notify`** | 仅通知／PubSub／可丢缓存丢失；**会话权威仍可用** | PG 补读；已鉴权 Run **继续**；SSE 可恢复 | 把通知丢失当成须拒收一切 Run |
| **S · `redis_session`** | 会话／撤销权威不可用 | **fail-closed**；API `ready` → not-ready；受保护受理／Worker 重验失败可见 | 用旧 Grant 绕过；放宽 ready 冒充「整 Redis 宕仍认证」 |
| **整 Redis 容器停** | N+S 同时不可用 | 按 **S** 处理（认证优先）；**不**用本场景勾选「可恢复受理」 | 用停整容器冒充 **DRILL-F2a** |

限流缓存（C）故障：策略已在阶段②钉死为 **`degrade_local_token_bucket`**（见 [OPS／演练冻结](./云舟-RELEASE-1.0-阶段②-OPS与演练冻结.md) §3／DRILL-F2c）；**不得**与 S 混写为同一 ready 条件而不说明；**禁止**静默无限流。

---

## 5. 旧路径退役（OPS-C4）

### 5.1 退役对象清单

| ID | 旧路径 | 退役条件 | 证据 |
| --- | --- | --- | --- |
| D-01 | API 进程内长时间课堂图 / BackgroundTasks 冒充持久执行 | 切片 E；无新 thread 再入该路径 | 路由/入口关闭 + 负向测试 |
| D-02 | API 直调模型（课堂及画像/诊断/课纲） | YZ-AC-08；密钥矩阵终态 | K-03/K-04 + 主路径观测 |
| D-03 | 单 `worker` Compose 语义冒充「已三进程」 | 三入口落地且可独立启停 | Compose 服务列表 + 启停记录 |
| D-04 | 「过渡双轨仍由 API 调模型」完成叙事 | 需求终态已定 | 验收报告明确否定该叙事 |

### 5.2 退役 runbook（步骤级，无代码）

1. **清单确认**：代码与配置中所有模型客户端装配点归属进程；API 侧清零。  
2. **双跑窗口**（可选且有界）：仅允许旧引擎服务未迁移 thread；新命令按 `engine_version` 路由；监控两队列。  
3. **排空**：关双开关 → 冻结存量新执行 → 等待 active Run 结束或超时取消 → 切换钉扎。  
4. **切断**：关闭旧写入口；保留只读历史 hydrate（若产品需要）。  
5. **负向验收**：请求旧写入口 → 明确拒绝；已有 v2 thread 新 Run → 明确拒绝（排空模式）；杀 Agent Worker → API 无模型出站。  
6. **签字**：YZ-AC-03/08/09 + OPS-C4；报告写明「未将密钥回灌 API」。

### 5.3 伪完成红线

下列**一律不得**记为退役或回滚成功：

- 临时把 `MODEL_API_KEY` 注入 `api`「先恢复功能」；
- 仅证明三容器 `Up` 而无主路径 Worker 调用观测；
- 未排空即把含审批/动作的 thread 交回旧引擎；
- 仅「无新 v2 thread」却未关 `admit_new_execution_commands` 仍持续受理新 Run。

---

## 6. 观测设计（交付最小集 · OPS-C3 / YZ-AC-06）

### 6.1 关联链

延续主方案：`request_id → thread_id → run_id → attempt_id → action_id`；依赖任务增加 `task_id` / `task_type`。对外不暴露内部凭证。日志遵守 T0.3：不落 Prompt 原文、隐藏 reasoning、完整 stdout、密钥。

### 6.2 `service` 与指标

| 维度 | 要求 |
| --- | --- |
| 日志 `service` | 至少 `api` / `agent_worker` / `sandbox_worker` / `web`（替代旧笼统 `worker`） |
| OTel `service.name` | 与上表一致；可关 OTel，但开启时不得三进程同名 |
| 队列标签 | `classroom_run` vs `dependency_model`（及 sandbox 队列名） |
| Redis 故障标签 | 区分 `notify_miss` vs `session_store_fail`（禁止混成单一 `redis_down` 假绿） |

**关键指标（可刮取即可；阈值后置）：**

| 类别 | 指标方向 |
| --- | --- |
| 受理 | 命令受理延迟、幂等拦截计数、双开关拒收计数 |
| 队列 | 分队列积压、领取延迟 |
| 租约 | 接管次数、fencing 拒绝次数 |
| 运行 | 首可见内容延迟、回合完成、失败率、预算超限、取消完成延迟 |
| 依赖任务 | 成功率、超时、`failure_code` 分布、**`apply_status` 分布**（含 `not_applied`／`superseded`） |
| Journal | 追加失败、补读次数、游标 410 率、表大小（可选） |
| Checkpoint | 读写错误、池耗尽、业务恢复次数 |
| 删除冻结 | 冻结拒写次数（与镇岳 C-SEC／P5 对齐；供 DRILL-F6） |
| HTTP | 既有 `/metrics` 直方图与 5xx（API）；ready 因 `session` 失败的计数 |

Worker 可不强制暴露与 API 相同的 HTTP metrics 面，但须有**等价刮取点**（sidecar、admin 端口或日志衍生——实施选定一种并写入交接）。

### 6.3 值班动作白名单

允许：查安全运行摘要、取消/隔离 Run、已授权对账、关工具/模型策略、**关双准入开关／进入排空模式**。  
禁止：生产控制台任意改图 State / 业务 time travel。

---

## 7. 演练矩阵（交付级）

> 原则：规格写「可恢复 / 可回滚」必须有**场景 ID、步骤、期望、记录位**；口头「测过」不算。环境：local 集群模拟或类 staging Compose；**不**要求本轮生产演练签字。实施前**禁止**用「停整个 Redis 容器」冒充 F2a。

### 7.1 故障演练（YZ-AC-04）

#### DRILL-F1 · 杀 `agent_worker`（按故障点唯一期望）

覆盖 Classroom Run **与**依赖模型任务各至少一例。全程：**API 无模型直调**；无脏写。对照方案 A §15.2。

| 子场景 | 故障点（注入时状态） | **唯一**期望 |
| --- | --- | --- |
| F1-a | Worker 执行中崩溃；无未知副作用；动作收据完整 | **租约回收 → 新 attempt 业务级恢复**（证明恢复能力，不得用「直接全体失败」过关） |
| F1-b | 工具已派发；外部结果未知 | **对账中，不盲目重派** |
| F1-c | 助手／业务终态已提交；其后 checkpoint 写失败或 Worker 再崩 | **不得重新生成／再提交**；权威消息与 Run 终态优先 |
| F1-d | 证据不足、不可安全恢复 | **允许明确失败终态**（唯一可走「安全失败」分支的子集） |

记录：时间线 + 子场景 ID + 指标／日志摘录（脱敏）。**否决：** 仅跑「杀进程 → 失败」而无 F1-a 恢复证据却勾选 YZ-AC-04。

#### 其他故障场景

| 场景 ID | 注入 | 覆盖任务 | 期望结果 | 记录 |
| --- | --- | --- | --- | --- |
| **DRILL-F2a** | 仅丢 `redis_notify`（会话仍可用：停 PubSub／刷通知键，**不**毁会话权威） | 进行中 SSE／唤醒 | PG 补读；Run 继续；SSE 可恢复；不丢 Run 终态语义 | 时间线 + 区分 notify 标签 |
| **DRILL-F2b** | `redis_session` 不可用（或整 Redis 按 S 处理） | 受保护受理／Worker 重验 | **fail-closed**；ready not-ready 或受理失败可见；**不**要求继续正常受理 | 同上 |
| DRILL-F3 | SSE 断线重连 | 课堂流式 | 游标行为符合契约；重进可见进度/结果 | 客户端步骤 + 服务端 seq |
| DRILL-F4 | 旧 worker 晚到（模拟过期 fencing） | 已接管 Run | fencing 拒绝脏写；计数可刮取 | fencing 拒绝日志/指标 |
| DRILL-F5 | 杀 `sandbox_worker` | Playground 执行中 | 任务失败或重试入队可见；不记假通过；无密钥进执行环境 | 结果态 + 文案口径对照 |
| **DRILL-F6** | **H1 夹具**：暂停在「冻结检查已过、checkpoint／draft／journal **写未提交**」→ 触发删除冻结 → 释放旧 worker | 删除／data_rights 与晚写竞态 | **无用户内容重建**；写路径拒绝可刮取（对齐穹顶写屏障／镇岳 P5） | 夹具步骤 + 拒写指标；**禁止**生产挂起钩子 |

> F6 夹具实现属阶段②取证前置规格，可与镇岳／明镜共用场景 ID；未钉本期望前，相关写路径／删除流程模块不得编码宣称已关闭 H1。

### 7.2 回滚与退役演练（YZ-AC-05 / OPS-C4）

| 场景 ID | 步骤 | 期望 | 禁止 |
| --- | --- | --- | --- |
| **DRILL-R1** | 关 `admit_new_v2_thread` + `admit_new_execution_commands` → 排空或取消在途 → **负向**：对**已有** v2 thread 再发新 Run／Help／依赖任务 | 无新 v2 thread；**新执行命令明确拒绝**；在途有终态 | 回流旧引擎；仅断言「无新 thread」却放过新 Run |
| DRILL-R2 | 模拟「功能压力」下试图给 API 灌模型钥 | 启动断言或人工检查 **拒绝**；记录为反例 | 勾选密钥矩阵完成 |
| DRILL-R3 | 样本 thread：冻结 → 排空 → 切 `engine_version` → 旧入口写请求 | 切换成功；旧写拒绝 | 双引擎同写 |

### 7.3 迁移与容量冒烟（YZ-AC-02 / YZ-56-R7 有条件）

| 场景 ID | 内容 | 通过标准 |
| --- | --- | --- |
| DRILL-M1 | 双轨迁移按 §4.1 顺序执行一次（含故意失败中止演练：业务迁移失败则不得启动切流） | 有文档步骤 + 一次成功 + 一次中止 |
| DRILL-M2 | API×N + Agent×M + Sandbox×K 领取正确性冒烟 | 无重复领取写冲突；fencing 正常 |
| DRILL-M3 | 备份对象清单核对（业务 + `langgraph_runtime` + journal） | 清单齐全；可选做一次恢复冒烟（RPO/RTO 数值不冻结） |

### 7.4 密钥与主路径（YZ-AC-01/08/09）

| 场景 ID | 内容 | 通过标准 |
| --- | --- | --- |
| DRILL-K1 | K-01～K-05 全跑 | 全部通过 |
| DRILL-K2 | 真实主路径：课堂教学 + 画像或课纲依赖 + Playground | 模型调用观测仅在 `agent_worker`；业务不倒退（产品验收协同）；依赖任务 `apply_status` 可观测 |

### 7.5 证据包模板（明镜可用例化）

每次演练记录至少含：场景 ID（含子场景）、环境、操作者、开始/结束时间、步骤摘要、期望 vs 实际、关联 `request_id`/`run_id`/`task_id`、指标或日志摘录（**脱敏**）、结论（通过/失败）、缺陷单号。

---

## 8. 验收映射（交付勾选）

| 验收 ID | 本设计章节 | 证据类型 |
| --- | --- | --- |
| YZ-AC-01 | §1、§2 | 三入口启停 + K-01/K-02 |
| YZ-AC-02 | §4.1、DRILL-M1 | 迁移 runbook + 演练记录 |
| YZ-AC-03 | §4.2–4.3、DRILL-R3 | engine 钉扎 + 样本迁移 |
| YZ-AC-04 | §7.1 | **F1-a～d**、F2a／F2b、F3–F6 记录 |
| YZ-AC-05 | §4.4、§7.2 | **R1（含负向）**、R2 记录 |
| YZ-AC-06 | §6、DRILL-M2 | scrape / 日志分 service；notify vs session 标签 |
| YZ-AC-07 | §0.2 | 验收报告非目标声明（含「不承诺整 Redis 宕仍认证」） |
| YZ-AC-08 | §3.1、§5、DRILL-K2 | 调用链改造 + 无 API 持钥 + Application CAS |
| YZ-AC-09 | DRILL-K2 | 真实主路径，非仅启动 |
| OPS-C1 | §3.1 | 契约冻结签字（编码前；**须含 0.2 字段集**） |
| OPS-C2 | §2 | 设计 → 交付取证 |
| OPS-C3 | §6 | 交付取证 |
| OPS-C4 | §5、DRILL-R1/R2 | 退役与反例记录（含双开关排空） |
| C-SEC／H1 | DRILL-F6 | 与镇岳删除写屏障联测 |

---

## 9. 风险与残余项

| ID | 风险 | 缓解 |
| --- | --- | --- |
| R-OPS-01 | 共享镜像可 import SDK → API 装配回潮 | K-02/K-04；bootstrap 边界评审；import-linter |
| R-OPS-02 | 共池导致依赖任务拖死教学 Run | 分队列观测；DRILL-M2；必要时物理分队列 |
| R-OPS-03 | 双轨顺序颠倒导致 checkpoint/业务漂移 | §4.1 失败中止；DRILL-M1 |
| R-OPS-04 | 排障密钥回灌被误记完成 | OPS-C4 红线；DRILL-R2 |
| R-OPS-05 | 观测未分 `task_type`／`apply_status` → 假绿 | OPS-C3 门禁 |
| R-OPS-06 | 在途模型费用（fencing 后仍计费） | 连接取消 + 供应商超时；滚动窗口限制（实施与灵枢协同） |
| R-OPS-07 | 用整 Redis 宕冒充「可恢复」 | F2a／F2b 拆分；§0.2 Out |
| R-OPS-08 | 仅关新 thread 假排空 | 双开关 + DRILL-R1 负向 |
| R-OPS-09 | F6 夹具误留生产挂起钩子 | 仅测试注入点；生产构建剔除 |

**待实施选定（不阻本设计 0.2 采纳／阶段② OPS 冻结）：** Worker metrics 暴露方式；物理分队列阈值；journal 清理 cron 初值；排空「等到终态 vs 明确取消」默认。**限流 C 降级**已钉死（见阶段②冻结 §3），不再「待选定」。

---

## 10. 环境 / 发布 / 监控 / 回滚 / 手册（交接摘要）

| 类别 | 结论 |
| --- | --- |
| **环境变更** | 本文件仅设计；实施期将根 Compose / staging 示例对齐三入口与按进程 secret（另开任务）；ready 须区分 session vs notify |
| **发布变更** | **不**批准对外灰度；交付层可在 local/类 staging 取证 |
| **验证结果** | 本文为设计 **0.2 修订稿**；**未**跑真机演练（取证属阶段 ③） |
| **监控告警** | 交付：可区分、可刮取（含 `apply_status`、notify/session、冻结拒写）；pager / 对外 SLO **外置** |
| **回滚路径** | 关双开关 + 排空/取消；禁密钥回灌；禁旧引擎回流含新动作 thread |
| **操作手册（实施期交付物）** | ① 三入口启动与密钥矩阵检查清单 ② 双轨迁移 runbook ③ 旧路径退役／排空 runbook ④ 演练步骤与证据包（可与明镜用例合并） |
| **下一角色** | 北辰：收口各角色回写声明后冻结阶段①；玄武：Application CAS／并发；镇岳：F6／会话 fail-closed 联签；明镜：DRILL-* 用例化；灵枢：模型网关仅 Worker |
| **下一步** | 本专文已对齐 [一致性契约补丁](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)；**方可**对 OPS-C1／F1／F2／R1／F6 进入冻结签字流程（仍须阶段②专业前置关闭后编码）；再实施 Compose 三入口；按 §7 取证后方可勾选交付验收 |

---

## 11. 文档验证

- [x] 覆盖三入口 Compose、L1 密钥注入、OPS-C1～C4、`engine_version` 迁移、旧路径退役、观测与演练矩阵  
- [x] 与需求终态「API 不持模型凭据」、L1「允许同镜像异 SDK」一致  
- [x] 明确交付 vs 灰度边界（YZ-AC-07 / O6 / O8）  
- [x] **0.2**：OPS-C1 增补 `input_snapshot_ref`／`expected_resource_version`／`conflict_reject` 默认／`apply_status`；CAS=Application；Worker 不直写权威表  
- [x] **0.2**：`redis_notify` vs `redis_session`；§4.4 双轨；F2a／F2b；不承诺整 Redis 宕仍认证  
- [x] **0.2**：双开关 + 排空；DRILL-R1 负向  
- [x] **0.2**：DRILL-F1 故障点唯一期望表；DRILL-F6 删除写屏障夹具  
- [x] 文首对齐穹顶一致性契约；标明 OPS-C1／F1／F2／R1 修订后方可冻结  
- [x] 无业务代码；无真实密钥  

**设计签字（运维 · 阶段 ① · 0.2）：** 云舟 · 2026-09-23 · **交付级运行与迁移设计 0.2 可采纳（机制已按用户认可修订，并回写对齐 [一致性契约补丁](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)）**；OPS-C1／F1／F2／R1／F6 **修订已完成**，可进入冻结签字；**不等于**编码准入或拓扑已落地；实施与取证另开。
