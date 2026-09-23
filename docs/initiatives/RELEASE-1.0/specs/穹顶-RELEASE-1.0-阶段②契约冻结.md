# 穹顶 · RELEASE-1.0 · 阶段②契约冻结声明

| 项目 | 内容 |
| --- | --- |
| 文档性质 | **阶段②专业前置 · 契约／字段／路径终名草案**（**可实施级**；**不**写业务代码；**不**单独构成编码准入） |
| 日期 | 2026-09-23 |
| 版本 | RELEASE-1.0 |
| 作者 | 穹顶 |
| 依据 | [跨文档一致性契约补丁](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md) · [主设计 §4／§6／§9.2](./穹顶-RELEASE-1.0-技术设计.md) · [方案 A](./Classroom-Agent-技术架构重设计-LangGraph与运行时Harness.md) · [方案 B](./项目代码模块化与依赖隔离方案.md) · [穹顶评审 C-TD-01～07](../reviews/穹顶-RELEASE-1.0-技术方案评审.md) · 用户 **Q-02=A** |
| 状态 | **编码前冻结（草案终名已选定一套）** — 待北辰汇总各方阶段②冻结物后，**另请用户确认编码准入** |

> **效力硬句：** 本文件钉死下列模块的**终名与形状**后，对应契约模块方可进入**编码准入候选**。仍须北辰汇总 + **用户明确确认编码准入**后，方可调度玄武／织梦写业务代码。削弱 L3-R／R9 可程序区分、合并 Redis N／S、恢复并行 `harness/` 目录 → 作废本冻结并重评。

---

## 0. 关闭范围与非目标

| In（本档钉死） | Out（本档不钉／他责） |
| --- | --- |
| `task_semantics` 枚举全集与 `request_help` 关系 | OpenAPI 完整 YAML／Zod 逐字段草稿（可后补，形状须服从本档） |
| `run.outcome`／业务结果字段与 R9 程序区分表 | C-TD-01 §15.2 全表映射（云舟＋明镜） |
| transient 错误码**集合形状** + 重试界**默认数值**（可校准） | C-TD-02 Redis C 域降级策略枚举终选（云舟＋镇岳） |
| OpenAPI/v2 classroom **命令与事件关键路径清单** | C-TD-03／04（镇岳脚注／流光直链） |
| C-TD-05 主设计 Redis 勘误；C-TD-06 `harness`→`runtime` 决议 | IX-C*／FZ／OPS-C*／C-SEC 他角色冻结正文 |

---

## 1. `task_semantics` 枚举（编码前冻结）

### 1.1 终名全集

| 值 | 含义 | 典型写入条件（服务端） |
| --- | --- | --- |
| `explain_execution` | 解释**该次**已鉴权练习／执行结果 | `intent=user_turn` 且业务规则判定须绑定指定执行事实（如已鉴权 `practice_snapshot` 等） |
| `general_tutor` | 一般辅导／课稿讲解（**无**「已解释该次真实执行」义务） | `intent=user_turn` 且规则未要求解释该次执行 |
| `explicit_help` | 显式求助后的确定性求助／补讲语义 | **`intent=request_help` 受理时强制写入**（见 §1.2） |

> **冻结句：** Classroom 单回合教学意图仅允许上表三值。禁止客户端自报任意 `task_semantics`；禁止用 `ModelPolicyRef` 改写本字段（对齐补丁 **M5**／灵枢 §3.5）。

### 1.2 与命令 `intent`／`request_help` 的关系（钉死）

| 命令面 `intent` | 服务端写入的 `task_semantics` | 说明 |
| --- | --- | --- |
| `user_turn` | `explain_execution` **或** `general_tutor` | 由**已鉴权** `context_refs` + 业务规则解析；同 ref 可异语义（`AC-M5-01`／`t05.same_ref_diff_intent`） |
| `request_help` | **恒为** `explicit_help` | 不要求模型从自然语言识别「是否求助」；不经 `user_turn` 猜测改写 |
| cancel／retry／approval 等 | **不**写入新教学 `task_semantics` | 控制命令，不改变本轮教学意图枚举生产规则 |

```text
客户端只报 intent（user_turn | request_help | …）
  → API 受理：鉴权 refs + 规则 → 写入 Run 固定输入.task_semantics
  → DependencyResolver / Policy：只读 task_semantics → requirement × availability
  → 模型：不可改 task_semantics / requirement
```

### 1.3 与依赖维的典型映射（实施对照；场景行可增不可冲突）

| `task_semantics` | 指定练习执行结果之典型 `requirement` |
| --- | --- |
| `explain_execution` | `task_required` |
| `general_tutor` | 多为 `optional`（同资源不得因此升 `authority`） |
| `explicit_help` | 按 Help／Dial 确定性规则；**不得**用限制帮助绕过安全失败 |

---

## 2. `run.outcome`／业务结果字段与 R9 程序区分（编码前冻结）

### 2.1 运行事实 vs 业务结果（分轨）

| 字段 | 终名／形状 | 语义 |
| --- | --- | --- |
| `run.status` | 主设计 §4.3 状态机（`queued`…`succeeded`／`failed`／`cancelled`／`recovering` 等） | **传输／执行生命周期**；`succeeded` ≠ 课程完成 ≠ 原教学任务完成 |
| `run.outcome` | 见 §2.2 | **业务结果类别**；仅在 Run **终态**写入；非终态为 `null` |
| `original_task_completed` | `boolean`（终态必填） | 原受理教学任务是否在契约意义上完成 |
| `dependency_resolution` | `DependencyResolutionItem[]` | 见 §2.3；UI／评测**禁止**只读模型文案 |
| `notices`／`notice` Parts | 结构化码 + 安全文案 | T05-B／限制帮助必可观测 |
| 安全拒绝 `code` 族 | 独立命名空间（§3.2 非 transient） | **禁止**映射为 `outcome=limited` |

**不**新增 `run.status=limited`。限制帮助允许：`status=succeeded` + `outcome=limited` + `original_task_completed=false`。

### 2.2 `run.outcome` 终名枚举

| 值 | 何时写入 | 对应产品结果 |
| --- | --- | --- |
| `completed` | 终态且原任务完成 | 全量成功 **或** **T05-B**（仅 `optional` 不可得且权威／任务必要完整） |
| `limited` | 终态且限制帮助 | **限制帮助**（`task_required` 最终 `unavailable` 且 `authority` 完整） |
| `failed` | 终态失败 | **T05-A**（`authority` 最终 `unavailable`）或不可恢复系统／策略失败（非安全软化） |
| `cancelled` | 取消胜出 | 用户／系统取消终态 |
| `null` | 非终态（含 `recovering`、仍有 transient 余量） | **恢复／等待** — **不是** A／B／限制帮助 |

### 2.3 `dependency_resolution[]` 项形状（终名）

```text
DependencyResolutionItem {
  ref: string                    # 已鉴权引用 id／稳定键
  ref_type: string               # 如 practice_snapshot | curriculum_version | …
  requirement: authority | task_required | optional
  availability: ok | transient | unavailable   # 终裁时不应残留 transient
  reason_code: string            # 稳定原因码（含 §3 集合内或安全族）
}
```

### 2.4 R9 程序区分表（禁止仅靠模型文案）

| 产品结果 | `status` | `outcome` | `original_task_completed` | 充分程序条件（摘要） |
| --- | --- | --- | --- | --- |
| **T05-A** | `failed` | `failed` | `false` | 存在 `requirement=authority` 且终裁 `availability=unavailable`；**无**成功教学 `message.committed` 作为「已完成讲解」证据 |
| **限制帮助** | `succeeded` | `limited` | `false` | 全部 `authority` 为 `ok`；至少一 `task_required`→`unavailable`；已提交 journal **无**绑定缺失 task_required 的执行事实 citation／`tool_activity`（H4） |
| **T05-B** | `succeeded` | `completed` | `true` | 权威与任务必要完整；存在 `optional`→`unavailable`；须有对应 `notice`／`notices` |
| **恢复中** | `recovering` 等非终态 | `null` | 省略 | 仍有 `availability=transient` 且重试余量＞0；**禁止**当 A |
| **安全拒绝** | `failed` 或受理前 HTTP | `failed` 或无 Run | `false`／N/A | `code` ∈ 安全族；**禁止**写成 `limited` |

**验收红线：** 不得仅凭 `status=succeeded` 认定「解释指定练习」通过（须 `outcome≠limited` 且 `original_task_completed=true`，并满足夹具收据断言）。

---

## 3. transient 错误码集合形状 + 重试界（编码前冻结 · 默认可校准）

### 3.1 集合形状（钉死）

| 项 | 终名／规则 |
| --- | --- |
| 归属判定 | 仅当错误码 ∈ 集合 **`TRANSIENT_ERROR_CODES`** 时，DependencyResolver 可将 `availability` 标为 `transient` |
| 集合类型 | 服务端常量／配置表（字符串码）；OpenAPI 以 `enum` 或 `x-transient-codes` 扩展列出；**前端／评测以成员资格判定，禁止子串猜测** |
| 写入位置 | `DependencyResolutionItem.reason_code`；Run 恢复事件可选回显同一码 |
| 校准规则 | 允许运维／压测后**增删成员或改数值**，但须保持：非集合码**不得**标 transient；安全族码**永不**入集合 |

### 3.2 默认成员（RELEASE-1.0 初值 · 可校准）

**∈ `TRANSIENT_ERROR_CODES`（可恢复）：**

| code | 含义 |
| --- | --- |
| `DEP_TIMEOUT` | 依赖读超时 |
| `DEP_CONNECTION_RESET` | 依赖连接中断／重置 |
| `DEP_UPSTREAM_UNAVAILABLE` | 上游暂时不可用（5xx／连接池耗尽等可恢复类） |
| `DEP_CACHE_MISS_PENDING` | 缓存 miss 后权威源回查尚未完成（miss 本身非终态） |

**∉ transient（直接 `unavailable` 或安全路径）：**

| code | 处理 |
| --- | --- |
| `DEP_NOT_FOUND` | `unavailable` |
| `DEP_VERSION_INVALID` | `unavailable` |
| `AUTHZ_DENIED`／`SESSION_REVOKED`／`DELETION_FROZEN` | **安全路径**；禁止 `limited` |
| `RUN_IN_FLIGHT`／`CONFLICT_REJECT` | 受理冲突；非依赖 availability |
| `EVENT_CURSOR_EXPIRED` | 传输恢复；≠ Worker 缺课稿 |

### 3.3 重试界默认数值（可校准 · 非 SLO 承诺）

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `MAX_TRANSIENT_RETRIES` | **3** | 单依赖解析阶段最大重试次数（不含首次尝试） |
| `TRANSIENT_BACKOFF_MS` | **[200, 500, 1000]** | 与次数对齐的退避；超出则切 `unavailable` 或保持 transient 至预算耗尽后终裁 |
| `TRANSIENT_BUDGET_MS` | **5000** | 依赖解析阶段 wall 预算；耗尽且仍失败 → 按 requirement 终裁（不得无限 transient） |
| `MAX_CONTEXT_REPAIR_ATTEMPTS` | **1** | schema／结构化修复（对齐方案 A §16）；**独立**于依赖 transient 计数 |

> 校准须保留「有界」与「安全码永不 transient」；改默认须在本档或后续 ERRATA／补丁留痕，禁止静默放宽为无限重试。

---

## 4. OpenAPI / v2 classroom 命令与事件关键路径清单（编码前冻结）

> 前缀：`/api/v2/classroom`。写命令须 `Idempotency-Key`；响应带 `request_id`。精确 schema 实现期补齐，**不得**增删下表职责或另开平行公共事件通道。

### 4.1 REST 命令／查询

| 方法 · 路径 | 职责 |
| --- | --- |
| `POST /threads` | 按已确认 goal／课纲版本幂等创建或获取 thread |
| `GET /threads/{thread_id}` | 读 thread 元数据（非完整快照时可薄） |
| `GET /threads/{thread_id}/snapshot` | `REPEATABLE READ` 一致性快照：`last_seq`、已提交消息、当前 Run、草稿、等待动作／审批、教学投影、`can_send` 等 |
| `GET /threads/{thread_id}/messages` | 历史消息分页（`before_seq`）；**不**启动模型 |
| `POST /threads/{thread_id}/runs` | 受理 `user_turn`／`request_help`；写入 `task_semantics`；仅受信 `input` + 已鉴权 `context_refs` |
| `GET /runs/{run_id}` | 查询 Run：`status`／`outcome`／等待原因／错误／已提交结果引用／`dependency_resolution` |
| `POST /runs/{run_id}/cancel` | 持久取消请求（≠ 回滚已发生动作） |
| `POST /runs/{run_id}/retry` | 仅安全失败且无其他 active Run 时开新 attempt |
| `POST /runs/{run_id}/approvals/{approval_id}/decision` | 审批决定（能力保留；首期产品入口 Out） |
| `GET /threads/{thread_id}/events` | 单一公共 SSE（`after_seq`／`Last-Event-ID`）；先落库后读出 |

受理前错误 → HTTP；受理后失败 → 事件／`run.outcome`；**禁止**用 202 冒充最终业务成功。

### 4.2 公共事件类型（`classroom.events.v1`）

| `type` | 职责 |
| --- | --- |
| `run.accepted`／`run.started`／`run.waiting`／`run.completed`／`run.failed`／`run.cancelled` | 运行生命周期；`run.completed` 携带终态 `outcome`／`original_task_completed` 投影 |
| `run.attempt.changed`／`run.cancellation.requested` | attempt 切换；取消请求已登记（≠ 已停止） |
| `message.accepted` | 用户消息已提交；校准 `client_message_id` |
| `message.started`／`message.part.delta`／`message.draft.reset`／`message.aborted` | 助手草稿生命周期；delta `offset`=UTF-8 字节 |
| `message.committed` | 权威消息 + 最终 Parts（含 `notice`） |
| `tool.requested`／`tool.waiting`／`tool.completed`／`tool.failed` | 公开工具状态与安全摘要 |
| `approval.requested`／`approval.resolved`／`approval.expired` | 审批子态；**单独** `resolved` 不解锁 Composer（M8） |
| `teaching.state.changed` | 版本化教学投影 |
| `practice.run.updated` | Playground 结果投影；不自动触发无关模型回合 |

heartbeat **不**推进 `seq`。内部审计不得挤占公共 seq。

---

## 5. C-TD-05 · 主设计 Redis N／S 勘误（已执行）

**问题：** 主设计 §2.1 原句「Redis（仅唤醒／限流／缓存；丢失可回退 PG 补读）」易被误读为「整 Redis 可回退／仍可认证」。

**勘误后口径（与补丁 M6／云舟 F2a·F2b 同效力）：**

```text
→ Redis.notify（N：唤醒／SSE 提示；可丢 → PG 补读；Run 继续）
→ Redis.session（S：会话／撤销加速；权威路径失败 → fail-closed／not-ready）
→ Redis.limit（C：限流缓存；显式降级，策略见云舟 C-TD-02）
总红线：不承诺「整 Redis 宕机仍可认证」
```

主设计拓扑相关句已同步改正（见同日修订）。读者冲突时以 **补丁 M6 + 本勘误 + 云舟双轨演练** 为准。

---

## 6. C-TD-06 · `harness/` → `runtime/` 命名决议（编码前冻结）

| 项 | 决议 |
| --- | --- |
| **目录／包名** | 与方案 B／主设计 §3.1 统一为 **`backend/app/runtime/`** |
| **方案 A §19** | 文内 `harness/` 树视为**命名债**；**实施切片 A** 落地时创建／迁移至 `runtime/`，**禁止**并行长期保留 `harness/` 包 |
| **术语** | 文档可称「Runtime Harness」指能力集合；代码 import 路径与模块名只用 `runtime` |
| **评测** | 「评测 harness」保持评测术语，**不**建 `harness/` 生产包 |
| **执行窗** | 切片 A／baseline W4；本档记决议，**本轮不改方案 A 全文搬迁**（避免无编码的大段改名噪音） |

---

## 7. C-TD 条件项收口状态（穹顶主责／仲裁）

| ID | 本档动作 | 状态 |
| --- | --- | --- |
| C-TD-01 | 仲裁原则：演练期望不得与方案 A §15.2／补丁冲突；全表映射仍归云舟＋明镜 | **他责进行中**（不挡本契约字段冻结） |
| C-TD-02 | Redis C 域策略枚举不在本档终选 | **他责** |
| C-TD-03／04 | 镇岳脚注／流光直链 | **他责** |
| **C-TD-05** | 主设计 Redis N／S 勘误 | **已关闭** |
| **C-TD-06** | `harness`→`runtime` 决议 | **已关闭（实施切片 A 执行）** |
| **C-TD-07** | 本档关闭契约 FZ 字段／错误码／路径子集；其余 IX／FZ／OPS／C-SEC／R7–R8 仍各主责 | **契约子集已关闭**；全量 §9.2 待北辰汇总 |

---

## 8. 编码准入候选声明（门禁）

1. **本冻结关闭后**：与本档钉死的契约模块（`task_semantics`／`run.outcome`／R9 字段／transient 集合形状／v2 路径与事件类型／`runtime` 命名）进入**编码准入候选**。  
2. **仍须：** 北辰汇总阶段②各方冻结声明 → **用户明确确认编码准入** → 方可调度玄武／织梦。  
3. **禁止：** 以本文件或阶段①规格冻结冒充编码准入；在候选未获用户确认前写业务代码。

对齐主设计 §9.2「契约 FZ 字段」与 OI-TD-01／02；灵枢须会签枚举与 R9 区分表无冲突（C-LS-02）。

---

## 附录 · 交接（穹顶 → 北辰）

| 项 | 内容 |
| --- | --- |
| 完成内容 | 落盘阶段②契约冻结声明；钉死 `task_semantics`／`outcome`／transient／v2 路径；关闭 C-TD-05／06；声明编码准入候选语义 |
| 权威路径 | `specs/穹顶-RELEASE-1.0-阶段②契约冻结.md`（本文件）；补丁；主设计 §4／§6／§9.2 |
| 已决 ID | Q-02=A；H1–H4／M5–M8（机制）；本档终名草案 |
| 未决（他责） | C-TD-01／02／03／04；IX／FZ／OPS／C-SEC 等他角色冻结；**编码准入**待用户确认 |
| 验证 | 静态对照补丁 M5／M6、主设计 §4.5／§6、方案 A §7／§14／§19；**无**代码／Hook |
| 遗留风险 | 他角色冻结未齐仍不可编码；数值重试界需压测校准 |
| 下一角色 | **北辰**（汇总）／灵枢会签枚举 |
| 下一步唯一动作 | 北辰纳入阶段②闭合包汇总；**勿**调度实现编码 |
