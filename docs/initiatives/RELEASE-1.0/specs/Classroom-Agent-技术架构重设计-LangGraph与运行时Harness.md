# Classroom Agent 技术架构重设计：LangGraph 与运行时 Harness

| 项目 | 内容 |
| --- | --- |
| 文档性质 | 全新技术方案；initiative 讨论稿，不是已批准的实施基线 |
| 日期 / 版本 | 2026-09-22 / 0.1 |
| 保存位置 | `docs/initiatives/RELEASE-1.0/specs/`（正式目录名由用户指定；相对惯例 `MVP-x.y` 的例外） |
| 设计输入 | 用户要求：旧信息仅作参考；重新设计承载当前业务的专业 Classroom Agent，考虑前端、FastAPI 网关、统一鉴权、LangGraph 编排与 harness |
| 术语说明 | 用户提到的 `langgraphql` 在本文按 **LangGraph** 理解，不引入 GraphQL |
| 与旧方案关系 | 独立方案，不以旧方案的 useChat、双通道、decide/reply、checkpoint 或阶段划分为前提；不覆盖旧文档 |
| 本次交付 | 技术设计文档；不修改产品状态、业务代码、依赖、数据库或部署 |

## 1. 设计结论

**Classroom 应是具有明确教学职责、受限行动能力和可靠运行机制的领域 Agent，而不是套一层图框架的聊天接口。**

推荐整体方案：

> Next.js Classroom 工作台 → 同源代理 → FastAPI API Gateway → 持久化 Run Control → 独立 Agent Worker → Classroom Harness → LangGraph 教学图 → 受控模型与工具 → 业务服务。

关键选择如下，均为本方案的技术建议，不等于已经实施：

| 决策 | 推荐方案 | 主要原因 |
| --- | --- | --- |
| Agent 形态 | 一个教学主 Agent + 有界工具循环 + 确定性控制节点 | 同时具备适应性与可验证边界，不默认引入多 Agent 协作 |
| 编排 | 自托管 Python LangGraph `StateGraph` | 支持条件路由、状态、中断与恢复；不要求采用 LangGraph Platform |
| 执行载体 | 独立 worker 执行持久化 Run | HTTP/SSE 连接不承担任务存活责任 |
| 前后端协议 | REST 命令 + 一个 thread 级 SSE 事件流 + 一致性快照 | 明确接收、执行、订阅、恢复，消除两套消息写入协议 |
| 前端状态 | 每 thread 一个 Classroom Session Store | 消息、运行、审批和工具状态由统一事件 reducer 更新 |
| Chat SDK | 不把 `useChat` 或 AI SDK 协议设为核心依赖 | 当前需求是完整 Agent 会话，不只是一次请求内的文本生成 |
| 持久化 | PostgreSQL 保存业务事实、Run、动作账本、可回放事件；独立 schema 保存图 checkpoint | 分清业务事实与执行恢复数据 |
| 通知 | Redis 仅加速唤醒、限流与缓存 | Redis 通知丢失不影响任务受理或事件恢复 |
| 权威边界 | 业务服务决定业务结果；harness 决定可执行能力；模型只产生受限建议 | Agent 不能通过 Prompt 获得越权能力 |

不以“节点多、工具多、框架多”定义专业程度。专业性体现为：教学行为有依据、行动可控制、过程可观察、故障可恢复、结果可验证。

## 2. 业务覆盖与自主性边界

### 2.1 当前业务如何被承载

| 业务 | 目标架构中的归属 | Agent 的职责 / 限制 |
| --- | --- | --- |
| 注册、登录、账号设置 | Account / Identity Service | 不作为模型工具；Agent 不处理密码、验证码、Cookie |
| 画像对话、画像确认 | Profile Service；未来可复用运行底座 | Classroom 只读取已授权画像投影；不能静默写“用户已掌握” |
| 目标诊断、个人课纲生成与修改 | Goal / Syllabus Service | 继续支持当前业务，不强制并入 Classroom 图 |
| 课纲确认后进入课堂 | Classroom Application + Curriculum Service | 校验已确认版本，绑定当前节点与课稿 |
| 解释、举例、提示、追问 | Classroom Agent | 在当前教学目标内选择策略，利用上下文和反馈调整表达 |
| 显式求助 | 确定性 Help Command + 教学图 | 先执行求助规则，再生成解释；不由模型决定是否响应求助 |
| 练习代码、快照、隔离运行 | Practice Service + Sandbox Worker | 可解释结果、建议修正；执行须有用户授权并走隔离服务 |
| 项目阶段验收 | Project / Assessment Service | 可解释要求与结果；不自行判定通过 |
| 证据、掌握、进度、徽章 | 对应业务服务及投影 | Agent 读取结果或提交受控候选；不能把文本声称变成业务事实 |
| 历史、导出、删除 | History / Data Rights Service | 涵盖新增 Run、消息、工具记录、checkpoint 与文件 |

当前个人课纲业务保留：最多 6 次非空诊断作答、课纲显式确认、按当前已保存课稿教学、不因诊断自动跳过节点、不由模型判定练习或项目通过。它们是产品约束，不是对旧技术结构的继承。

### 2.2 教学自主性分级

- **可自主**：选择讲解顺序、解释深度、例子和措辞；读取当前课稿；读取授权的练习结果；在预算内补充必要上下文。
- **可建议**：推荐下一步练习、指出可能误解、提出证据候选、提出业务动作意图。
- **须授权**：执行用户代码、创建消耗资源的任务；授权绑定具体动作、参数和代码快照。
- **不可自行决定**：确认课纲、授予掌握、跳节点、项目通过、删除账号、扩大工具权限、改变课程版本。

目标能力不等于立即开放新功能。首个 Classroom Agent 以解释、举例、求助、练习结果解读为核心；把运行按钮接入对话审批属于新的入口设计，需单独确认。默认保留现有 Playground 显式运行入口。

## 3. 系统分层与部署拓扑

```mermaid
flowchart TB
    UI[Next.js Classroom 工作台] --> Proxy[同源代理 /api/backend]
    Proxy --> API[FastAPI API Gateway]
    API --> Auth[统一认证与资源授权]
    API --> Control[Run Control / Classroom Application]
    Control --> DB[(PostgreSQL 业务与运行数据)]
    Control --> Notice[(Redis 通知与限流)]
    DB --> Worker[Agent Worker / Scheduler]
    Worker --> Harness[Classroom Runtime Harness]
    Harness --> Graph[LangGraph StateGraph]
    Graph --> Model[Model Gateway]
    Graph --> Ports[受限 Context / Tool / Command Ports]
    Ports --> Domain[Profile / Curriculum / Practice / Assessment 等业务服务]
    Domain --> DB
    Domain --> Sandbox[Sandbox Worker / 隔离执行器]
    Harness --> CP[(LangGraph Checkpoint Schema)]
    Harness --> Journal[公共事件写入与 Outbox]
    Journal --> DB
    DB --> Stream[Gateway SSE 事件读取]
    Stream --> UI
```

采用**模块化单体代码库 + 可独立运行的进程**：Web、API、Agent Worker、Sandbox Worker。不是先拆成四套独立微服务；业务服务在 worker 中可通过应用 Port 调用，不必为每个工具绕回 HTTP。

- API 进程负责短事务和连接，不运行长时间模型循环。
- Agent Worker 负责模型编排，不在本机执行用户代码。
- Sandbox Worker 负责外部隔离执行与结果归档，权限独立。
- Worker Scheduler 从 PostgreSQL 领取待执行任务；Redis 通知是降低轮询延迟的提示。
- 本地也启动真实 worker 路径，不以 `BackgroundTasks` 或 daemon thread 冒充持久执行。

这里有两个不同的 Gateway：**API Gateway** 管用户入口；**Model Gateway** 管模型供应商、预算和结构化输出。它们不能共用一套“认证即授权”的逻辑。

## 4. 核心概念与数据权威

### 4.1 标识必须分离

| 概念 | 含义 |
| --- | --- |
| `thread_id` | 一门个人课的课堂会话，关联 owner、goal、确认课纲版本 |
| `run_id` | 一次已受理的教学执行，例如用户发言或显式求助；可持续经过工具等待和审批 |
| `attempt_id` | 一次执行尝试；故障接管产生新 attempt，不产生新用户回合 |
| `message_id` | 稳定的用户或助手消息身份；与 SSE 事件 ID、模型消息 ID 不混用 |
| `client_message_id` | 前端发送前生成的关联 ID，用于匹配乐观消息和服务端受理结果 |
| `action_id` | 已登记的具体工具或业务动作；重试不得为同一副作用重新生成身份 |
| `approval_id` | 一次针对固定动作、参数与版本的授权请求 |
| `event_id` / `seq` | 事件唯一标识 / thread 内递增顺序；事件 ID 不承担排序职责 |
| `graph_thread_id` | 内部图 checkpoint 命名空间，采用 `run_id:attempt_id`，不暴露给浏览器 |

### 4.2 四类状态

| 状态 | 权威来源 | 可否由模型修改 |
| --- | --- | --- |
| 产品事实：课纲、当前节点、Dial、证据、掌握、项目结果 | 业务表和业务事件，由 Domain/Application 提交 | 只能提出建议 |
| 运行事实：排队、执行、等待、取消、完成、失败 | Run Control、动作账本和执行收据 | 不能直接改状态 |
| 图工作态：上下文引用、当前步骤、工具观察、待恢复位置 | LangGraph checkpoint | 图可更新，但不能覆盖前两类事实 |
| UI 投影：消息气泡、流式草稿、按钮状态 | 服务端快照与公共事件派生 | 浏览器只展示、提交命令 |

运行状态与教学状态正交：`run.status=succeeded` 不表示课程完成；`run.status=failed` 不表示学生答错；`sandbox.status=succeeded` 也不直接表示练习检查通过。

## 5. 前端工作台与调用方式

### 5.1 组件与状态职责

| 模块 | 职责 |
| --- | --- |
| Classroom Shell | 路由、登录态、thread 生命周期 |
| Session Store / Reducer | 每 thread 一个实例；处理快照、事件、运行与消息身份 |
| Conversation | 渲染 text、引用、工具状态、恢复状态；不直接请求模型 |
| Composer | 输入、发送、停止、重试；维护本地未提交草稿 |
| Teaching Panel | 展示当前课稿、节点、Dial 和进度投影 |
| Tool / Approval Panel | 展示动作参数、代码快照、授权与执行状态 |
| Classroom Client | 类型化 REST、SSE 解析、幂等、错误映射、重连 |
| TanStack Query | goal、profile、课纲和其他非会话查询；不与 Session Store 同时维护实时消息列表 |

可以复用现有 ChatMessage、Markdown、PromptInput 等视觉组件。它们与 AI SDK Hook 无必然关系。

本方案不采用 `useChat` 作为运行权威：`202` 受理、跨连接持续执行、审批、工具等待和统一事件日志不是一次 POST 文本流的附属状态。如果以后接入 AI SDK，只在视图适配层转换消息，不让 SDK 的消息缓存成为第二套会话权威。

### 5.2 前端生命周期

1. 获取 thread 的一致性快照：最近消息、运行、活动草稿、教学投影及 `last_seq`。
2. 初始化 Session Store；连接 `/events?after_seq=<last_seq>`。
3. 发送时生成 `client_message_id` 与命令幂等键，展示 `pending_acceptance` 用户气泡。
4. REST `202` 只表示受理；用关联 ID 校准用户气泡与 run，不追加助手完成消息。
5. 后续公共事件更新同一 Store，提交事件把助手草稿提升为已提交消息。
6. 重连只追事件；游标过期或检测到缺口才重新获取快照。
7. 离开页面关闭订阅、释放 Store；未提交输入可由前端草稿机制保留。

**新的推荐语义：关闭标签页或 SSE 断开不等于取消 Run。**已受理任务在预算内继续执行；用户点击“停止”才提交取消命令。这是相对当前请求内生成路径的体验变化，实施前需要明确确认，不能偷偷替换。

## 6. FastAPI Gateway 与统一鉴权

### 6.1 网关执行链

```text
Request ID / Trace
  → 路由与请求大小限制
  → Session 认证
  → CSRF / Origin 校验（写请求）
  → 路由级与用户级限流
  → 资源 owner / 状态 / capability 校验
  → Pydantic 契约校验
  → 命令受理短事务
  → 202 / 业务结果 / 明确错误
```

Next.js 同源代理只转发到固定 FastAPI 上游，保留 Cookie、CSRF、幂等键与必要 trace header。禁止客户端指定上游 URL；不在 Next.js 再维护一套用户身份或模型调用。代理不得缓存、缓冲 SSE，不把上游 Cookie 暴露到脚本。

### 6.2 统一身份与授权模型

- 保留当前账号能力，抽象 `IdentityProvider` / `SessionAuthenticator`；将来接 OIDC 不改变 Agent 身份模型。
- 浏览器使用 HttpOnly、Secure、SameSite Cookie；本地 HTTP 例外仅用于开发配置。
- 会话建议持久保存服务端撤销状态和到期时间，Redis 可作缓存；持久数据保存 session secret 的哈希而非明文。
- CSRF token 绑定当前 session，写请求同时校验受信 Origin；不能只判断两个客户端输入是否相等。
- 跨用户 thread、run、message、action、approval、artifact 一律返回 404；知道 UUID 不代表有权限。
- SSE 与 REST 使用同一认证链；禁止 URL 中携带长期 Token。
- SSE 在建立时及运行中定期检查会话撤销/过期；到期关闭连接，重新登录后从游标恢复。

### 6.3 身份如何到达 Agent

Gateway 为受理命令记录 `ExecutionGrant`：subject、owner、session 引用、允许的 intent、资源范围、授权版本、过期时间；这些记录不是模型可修改的参数。

Worker 领取 Run 后由服务端重建运行上下文，校验账号状态、删除冻结、session/授权版本，再注入 harness。队列消息只含 Run 标识，不携带原始 Cookie、密码、供应商密钥。

图节点通过受限 Port 访问数据；工具执行器从运行上下文取得身份，不接收模型传来的 `owner_user_id`。即使 schema 中出现其他用户的资源 ID，业务服务仍重新校验。

登录撤销或权限变化后，下一安全边界停止新的模型/工具动作；在途外部任务尽力取消。已真实发生的执行结果由受信内部对账流程归档，但不能据此继续 Agent 的后续动作。

## 7. Run API 与公共协议

采用 `/api/v2/classroom` 新契约，避免悄悄改变旧端点语义；浏览器仍经同源代理调用。

| 方法 / 路径 | 作用 |
| --- | --- |
| `POST /threads` | 根据已确认 goal 幂等创建/获取课堂 |
| `GET /threads/{thread_id}/snapshot` | 一致性会话快照与事件水位 |
| `GET /threads/{thread_id}/messages?before_seq=...` | 历史消息分页；不启动模型 |
| `POST /threads/{thread_id}/runs` | 受理 `user_turn` 或 `request_help` |
| `GET /runs/{run_id}` | 查询运行、等待原因、错误及已提交结果引用 |
| `POST /runs/{run_id}/cancel` | 请求停止，不等于回滚已发生动作 |
| `POST /runs/{run_id}/retry` | 对允许重试的失败运行开启新 attempt |
| `POST /runs/{run_id}/approvals/{approval_id}/decision` | 对指定审批提交 approve / reject |
| `GET /threads/{thread_id}/events?after_seq=...` | 单一公共 SSE 流：消息、运行、工具与教学投影事件 |

所有写命令带 `Idempotency-Key`，所有响应带 `request_id`。精确 OpenAPI 在实施前冻结；下面为本文建议的领域契约，不是当前已有 API。

### 7.1 受理示例

```json
{
  "intent": "user_turn",
  "client_message_id": "cm_01",
  "input": {"parts": [{"type": "text", "text": "请结合这段练习解释当前知识点"}]},
  "context_refs": [{"type": "practice_snapshot", "id": "snap_01"}],
  "expected_thread_version": 12
}
```

```json
{
  "data": {
    "run_id": "run_01",
    "user_message_id": "msg_user_01",
    "client_message_id": "cm_01",
    "status": "queued",
    "events_url": "/api/v2/classroom/threads/th_01/events"
  },
  "request_id": "req_01"
}
```

只接收本次输入及可校验引用，**不信任浏览器上传的完整聊天历史、system message、工具结果、掌握度或审批状态**。`context_refs` 逐个鉴权、限量、固定版本。

`request_help` 是明确 intent，可无输入文本。服务端走确定性求助规则，不要求模型从一句自然语言中识别“是否真的求助”。

### 7.2 错误语义

受理前通过 HTTP 返回 401 / 403 / 404 / 409 / 422 / 429 / 503；已经受理后的执行失败记录为 `run.failed`，不可用早已返回的 HTTP 202 冒充最终成功。

错误体包含稳定 `code`、安全 `message`、`request_id`、可选 `retry_mode`。`retry_mode` 区分重新提交输入、重试本 Run、等待工具对账和不可重试；不把所有错误都显示成“再发一次”。

## 8. 幂等、Run 状态机与取消

### 8.1 受理事务

在一个 PostgreSQL 短事务内：锁定 thread → 重新校验 owner/版本/状态 → 查询命令幂等记录 → 检查 active Run → 创建用户消息（若有）、Run、待执行 Job → 更新 active Run → 追加受理事件和 Outbox → 保存受理响应。

幂等键作用域为 `(owner, route_operation, resource_id, key)`，保存规范化请求 hash。同键同请求返回原受理结果，同键异请求返回 409。幂等记录在**受理时**创建，不等到模型回复完成。

`client_message_id` 另设 owner/thread 范围唯一约束，防止更换网络幂等键导致同一输入重复落库；复用 ID 却改变内容同样拒绝。查询幂等结果之前仍须执行认证与对象授权。

### 8.2 状态机

```text
queued → running → succeeded
            ├── waiting_for_tool → queued → running
            ├── waiting_for_approval → queued → running
            ├── recovering → queued → running
            └── failed
queued / running / waiting_* / recovering → cancel_requested → cancelled
```

- 一个 thread 同时只有一个 active Run；数据库 thread 行锁与 active Run 引用共同保证，而不是进程内 set。
- 等待工具或审批时保留逻辑 active slot，释放 worker 的物理执行租约。
- 新的不同命令遇到 active Run 返回 `RUN_IN_FLIGHT`，不隐藏排队多条用户发言。
- 执行中点击求助时，UI 提示先停止当前 Run；取消确认后再受理求助，不通过并行 Run 绕过互斥。
- Run 有执行预算和等待到期时间，审批不会无限占用课堂。
- `failed` Run 只有在可安全恢复、授权有效且没有其他 active Run 时才允许 retry；重复点击不会产生多个 attempt。
- `succeeded` 不允许原地 regenerate；未来若需要“换一种解释”，应是新的用户意图，不覆盖旧事实。

### 8.3 停止与竞态

取消是持久命令。Worker 在节点边界、每次模型片段处理和工具调用前检查；对模型连接和可取消工具发送终止请求。

最终提交与取消在同一 Run 行上进行锁定/CAS：谁先完成有效提交决定结果。完成先发生则返回已完成；取消先发生则不再提交助手最终消息。`cancel_requested` 不得被 UI 当作已停止。

取消不回滚已提交的 Help、练习运行或评测结果；消息中列明“已停止后续生成，哪些动作已经完成”。原有未提交助手草稿不进入权威历史。没有可靠取消能力的外部执行保持 `reconciling` 动作状态，由后台对账，不宣称已经被终止。

## 9. Classroom Runtime Harness

### 9.1 定义

Harness 是包围模型和图的运行环境，统一提供身份、上下文、能力、预算、执行、校验、持久化和观测。它不是单独一段 system prompt，也不是换一个 Agent SDK。

```text
Run 输入
  → 身份 / 能力解析
  → 版本化上下文装配
  → LangGraph 受控推理—行动—观察
  → 工具与业务命令执行器
  → 输出校验 / 原子提交
  → 公共事件与可恢复结果
```

### 9.2 必需组件

| 组件 | 输入 / 输出 | 强制约束 |
| --- | --- | --- |
| Run Executor | Run → attempt、图执行、终态 | 租约、fencing、取消、超时 |
| Context Builder | 授权资源引用 → ContextBundle | ACL、版本、预算、来源、可信等级 |
| Capability Resolver | 身份 + 业务状态 → 允许能力 | fail-closed；模型不能扩权 |
| Prompt / Policy Registry | 版本引用 → 教学指令与硬规则 | Prompt 与确定性 Policy 分离 |
| Model Gateway | 角色化请求 → 结构化提议 / 可见输出 | 密钥隔离、预算、schema、重试边界 |
| Tool Registry / Executor | 受限意图 → 已验证观察或 Job 引用 | 参数验证、授权、动作账本 |
| Business Command Executor | 动作 → 业务收据 | 事务、幂等、预期版本，不直写散落的表 |
| Output Guard | 助手候选 → 可提交 Parts | 引用来源、敏感字段、业务事实一致性 |
| Committer / Event Sink | 结果 → 消息、事件、运行终态 | 先落库后通知；不发布内部思维链 |
| Recovery Coordinator | 中断 / 失败 → 等待、恢复或安全失败 | 不盲目重放外部副作用 |
| Observability / Eval Hooks | 安全轨迹与指标 | 脱敏、版本关联、可验证行为 |

不直接引入完整通用 Deep Agents 默认工具集。借鉴其上下文管理、能力封装和执行约束思想，但当前课堂不需要任意文件系统、宿主 shell、自由联网或默认子 Agent 派生。

## 10. LangGraph 教学图

### 10.1 图是主要编排，不是 Service 中两个函数的外壳

```mermaid
flowchart TD
    S[START] --> Load[加载授权上下文与已提交收据]
    Load --> Policy[确定教学约束与可用能力]
    Policy --> Help{显式求助?}
    Help -->|是| HelpCmd[幂等提交 Help Command]
    Help -->|否| Plan[生成受限下一步提议]
    HelpCmd --> Plan
    Plan --> Gate[校验提议与预算]
    Gate -->|读取上下文| Read[受控检索 / 业务读取]
    Read --> Observe[校验并压缩观察]
    Observe --> Plan
    Gate -->|已允许的动作| Register[登记固定动作意图]
    Register --> Approval{需要用户授权?}
    Approval -->|是| Pause[interrupt 等待授权]
    Approval -->|否| Execute[通过 Command / Tool Port 执行]
    Pause --> Approved{授权有效且批准?}
    Approved -->|是| Execute
    Approved -->|拒绝 / 过期| Declined[终止该动作并记录决定]
    Declined --> Reply
    Execute --> Wait{外部任务未结束?}
    Wait -->|是| Suspend[持久等待结果]
    Wait -->|否| Observe
    Suspend --> Observe
    Gate -->|可回答| Reply[生成可见解释]
    Gate -->|禁止 / 预算不足| Safe[安全说明或确定性失败]
    Safe --> Guard[输出结构与事实校验]
    Reply --> Guard
    Guard --> Commit[幂等提交完整消息与 Run 终态]
    Commit --> E[END]
```

控制节点是确定性的；`Plan` 和 `Reply` 才需要模型。教学策略可包含直接解释、提示、例子、针对当前知识点的追问；不是必须先用模型制定一份长计划。

`Plan` 返回受限结构：`response_mode`、`next_action`、`tool_name`、`arguments`、`source_refs`。不输出自由 Python、任意工具名或隐藏推理过程。条件边基于已验证结构路由。

求助可以短路为“读取当前课稿 → 确定性应用求助规则 → 解释”，不为显示 Agent 能力而额外跑探索循环。只读工具在无依赖时可限量并行；业务变更串行执行。

### 10.2 State 与 Runtime Context

| 图 State：可 checkpoint | Runtime Context：每次由服务端注入 |
| --- | --- |
| run/attempt 标识、已固定输入引用 | 当前授权主体与有效 ExecutionGrant |
| graph、prompt、tool、policy 版本 | 已校验的 Context / Command / Tool Ports |
| ContextBundle 引用和版本摘要 | Model Gateway、事件 sink、取消探针 |
| 受限动作计划、动作 ID、执行收据引用 | 当前 worker 身份、fencing token |
| 工具观察的最小安全摘要 | 连接池访问封装、时钟和预算执行器 |
| 待审批 / 待工具的引用、输出草稿引用 | 运行时认证校验器 |

不把 Session、连接对象、原始 Cookie、模型密钥、完整个人画像或无限历史放进 State。节点返回新状态片段，不原地修改共享输入。

LangGraph 的 Runtime Context 用于注入依赖，不是安全边界本身。真正的权限仍由 Port 的服务端实现执行。节点不能拿到任意 SQL Session；允许通过受限 Command Port 产生副作用，而不是假定“所有图节点必须完全无副作用”。

### 10.3 框架接入边界

- 使用官方 `StateGraph`、持久 checkpointer、`interrupt` / `Command(resume=...)`。
- 图执行由 worker 驱动；Gateway 不公开 LangGraph 原始 invoke、state update、time travel 接口。
- 现有自定义模型网关可通过 `custom` stream 输出规范化可见片段；不强制所有供应商改用 LangChain ChatModel。
- 如果使用 `messages` stream，必须按节点/标签和内容类型 allowlist 过滤；不转发 planning token、reasoning、内部工具原文。
- Stream API 的版本差异封装在 LangGraph Adapter 内，前端只认项目公共协议。

## 11. 上下文、课程依据与记忆

Context Builder 生成有版本、有来源的 `ContextBundle`，而不是把数据库内容拼成一段大 Prompt。

| 优先级 | 内容 | 处理方式 |
| --- | --- | --- |
| 必需 | 系统行为、工具权限、确定性教学限制 | 不能被用户文本、检索结果覆盖 |
| 必需 | 已确认课纲版本、当前节点稿、当前教学状态 | 不允许被摘要替换；缺失则明确失败 |
| 必需 | 本次用户输入、明确授权的代码/练习引用 | 标记不可信输入，不当作系统指令 |
| 次优先 | 最近已提交对话、相关工具结果 | 按相关性和 token 预算保留 |
| 可压缩 | 已验证的历史摘要、画像偏好 | 标注来源、生成版本及覆盖消息范围 |
| 可选 | 经 ACL 检索的补充资料 | 引用可追踪，不允许改变课程权威 |

- 单独计算输入、输出、工具结果和恢复余量；预算不足先减少可选内容，不裁掉教学硬约束。
- 用户代码、网页和工具 stdout 都可能包含 prompt injection；只作为数据读取。
- 只从已提交内容生成历史摘要，记录 `through_message_seq`；删除、修订或版本变化时失效重建。
- 跨会话记忆不等于事实：偏好、候选误解和掌握证据分开保存，写入需要对应业务规则。
- 图 checkpoint 不承担跨会话长期记忆；每个新 Run 从业务数据重建上下文。
- 当前规模优先精确读取课稿和引用，不默认引入向量库/RAG 服务；未来检索也必须在查询谓词中带 ACL。

## 12. 工具、业务动作与人工授权

### 12.1 初始能力清单

| 能力 | 类型 | 默认策略 |
| --- | --- | --- |
| `read_current_lesson` | 只读 | 仅当前 thread 绑定的确认版本 |
| `read_learning_context` | 只读 | 返回最小画像与教学投影，不含账号敏感字段 |
| `read_practice_result` | 只读 | 本人、被授权引用的 snapshot/run，输出截断 |
| `read_project_requirements` | 只读 | 当前 goal 的项目要求；不执行验收 |
| `request_practice_execution` | 资源型副作用 | 首期默认关闭对话入口；启用时须明确授权具体快照 |
| `apply_help` | 确定性业务命令 | 由显式 intent 触发，不交给模型随意调用 |
| 掌握授予 / 课纲确认 / 节点跳转 / 数据删除 | 高影响业务 | 不注册为自由工具；走原有显式业务流程 |

每个工具定义 input/output schema、所需 capability、影响类型、超时、结果上限、幂等策略、可取消性、审计字段和错误分类。模型看到的参数不含可自行填写的 owner、权限集合或供应商凭证。

### 12.2 副作用账本

先持久登记 `ActionIntent(action_id, run_id, semantic_slot, arguments_hash, resource_version)`，再执行。动作状态为 `prepared → dispatched → succeeded / failed / reconciling`。

- 重复图节点执行先查询收据，不能重新调用已完成动作。
- `semantic_slot` 标识本 Run 中明确的一次业务目的，例如对某个 snapshot 的一次执行；同一目的不能靠生成新 action_id 绕过幂等。
- 发生副作用后，计划中相关动作冻结；恢复先对账，再继续解释，不让模型重新规划同一动作。
- 业务表、动作收据和业务事件在同一个应用事务提交。
- 外部调用在事务外，以 action/execution token 作为供应商幂等或查询关联。
- 如果供应商没有幂等或执行查询能力，就不能承诺 exactly-once：进入 `reconciling`，禁止自动再执行。超时重试仍遵循产品要求，由用户明确发起新的执行意图。

### 12.3 审批与 interrupt

审批记录绑定 actor、run、action、参数 hash、代码 snapshot hash、课纲/业务版本及到期时间。改变代码或参数必须重新授权。

图通过幂等操作登记审批后调用 `interrupt`。恢复会重跑中断节点，因此 interrupt 前不执行不可重复动作。用户只能提交 approve/reject，不能提交 `goto`、State、工具结果或任意 `Command`。

审批 API 再次鉴权，通过 CAS 消费一次决定。决定先落库；只有 checkpoint 已确认处于等待位置、执行租约已释放，scheduler 才允许恢复。即使用户极快点击，决定也不能丢失或与尚未暂停的 worker 并行执行。

`Command(resume=...)` 由服务端根据已验证审批记录构造。恢复节点重新校验决定、到期时间、资源版本和 Run 取消状态；只有有效批准进入执行，拒绝/过期走终止该动作的分支。LangGraph 负责暂停/恢复，不负责判断谁有权审批。

外部工具等待遵循同样的握手：先在业务表登记等待关联，检查已存在结果，再持久暂停；结果回调必须来自已认证执行器，幂等登记后唤醒。结果早于暂停到达时保留在账本，scheduler 在安全暂停完成后消费，不能依赖一次易丢通知。

## 13. 持久化、租约与恢复

### 13.1 推荐表与约束

| 数据 | 关键字段 / 约束 |
| --- | --- |
| `classroom_thread` | owner、goal、curriculum_version、business_version、active_run_id、event_head |
| `classroom_message` | message_id、thread、role、parts、run_id、message_order；完整已提交消息 |
| `agent_run` | intent、input_ref、status、graph/policy/prompt/tool versions、budget、grant_ref |
| `agent_attempt` | run、attempt、worker、lease_until、fencing_token、graph_thread_id |
| `agent_action` / `action_receipt` | run + semantic_slot 唯一；参数 hash、外部 execution_token、状态与结果引用 |
| `agent_approval` | 固定动作快照、allowed_actor、decision、expires_at、consumed_at |
| `run_output_draft` | run、attempt、message_id、revision、parts；与增量事件同事务更新 |
| `classroom_event_journal` | thread + seq 唯一、event_id、schema_version、公开 payload；有限保留 |
| `learning_event` / 领域业务事件 | 权威业务事实，追加不可变；不存逐 token 输出 |
| `job` / `outbox` / `command_idempotency` | 调度、通知、受理幂等；同相关业务事务提交 |
| `langgraph_runtime.*` | 官方 checkpointer 表；单独权限、迁移与保留策略 |

已完成消息是会话读模型；领域事件记录为什么发生业务变化；公共事件日志负责前端恢复。三者职责不同，但同一次提交须由统一事务产生，不由各模块独立双写。

### 13.2 租约与 fencing

Worker 使用 PostgreSQL 行锁 / `SKIP LOCKED` 领取工作，分配单调 `fencing_token`，定期续租。租约到期不意味着旧进程已经停止。

所有运行相关写入、公共事件追加、工具派发、最终提交都验证当前 attempt 和 fencing token；旧 worker 的结果被拒绝。外部调用前登记动作意图，接管者看到已派发动作只能对账，不能再次派发。

Run attempt 与外部执行器身份分离：已派发工具的迟到结果由受信 Tool Result Ingestor 按 action/execution token 幂等接收，不要求旧 attempt 仍有效；它只归档已发生的事实并通知当前协调器，无权恢复旧图或追加旧助手草稿。

运行等待与 worker 占用分开：`waiting_*` 无工作进程也能长期存在，由审批、工具结果或超时调度重新唤醒。通知至少一次，消费者依靠状态与唯一约束幂等。

### 13.3 Checkpoint 策略与实际保证

选择官方 `AsyncPostgresSaver`，独立 schema/连接池/数据库权限；初始化与升级在部署迁移阶段执行，不在每次用户请求内建表。图使用同步持久化模式作为默认候选，降低步骤完成但 checkpoint 未保存的窗口；具体包版本需联合锁定并做故障测试。

**checkpoint 提交与应用业务事务不是一个原子事务。**使用业务收据解决“动作已提交，但图还不知道”的窗口，不能靠所谓图事务覆盖业务事务。

恢复分两种，不混称“原地续跑”：

1. **已干净暂停的 attempt**：checkpoint 已落盘、上一 graph invocation 已退出且没有悬挂租约；审批/工具到达后可在相同 graph_thread_id 恢复。
2. **worker 崩溃或归属不确定**：废弃原 attempt，创建新 attempt 和新 checkpoint 命名空间；从固定输入、ContextBundle、动作意图/收据、审批和已提交事实构建 `RecoverySeed`，从显式恢复入口启动图。

第二种是**业务级恢复**，不声称从任意模型 token 或旧节点程序计数器精确继续，也不跨 thread 复制官方 checkpoint 内部表。这样旧 worker 即使晚写旧 checkpoint，也不能污染接管者的新图。

新 attempt 必须先对账已有动作，后调用模型；只读上下文允许重建，模型可能再次计费，预算累计到整个 Run。更新 attempt 时追加草稿重置事件，前端不把两次生成片段拼成一段话。

checkpoint 损坏时：有足够业务收据则按上述方式恢复；信息不足或副作用未知则安全失败/对账，不盲目从头执行。

## 14. 单一事件流、消息 Parts 与恢复一致性

### 14.1 公共事件协议

采用 `classroom.events.v1`。每条事件包含 `event_id`、`thread_id`、递增 `seq`、`type`、`schema_version`、时间与公开 data；运行相关事件带 run/attempt/message/action 标识。

```text
id: 148
event: message.part.delta
data: {"schema_version":1,"event_id":"evt_148","thread_id":"th_01","seq":148,"run_id":"run_01","attempt_id":"att_01","message_id":"msg_assistant_01","type":"message.part.delta","data":{"part_id":"text_01","offset":12,"delta":"这里的关键是"}}

```

该协议是项目自有协议，不宣称兼容 AI SDK UI Message Stream。SSE `id` 使用当前 thread 的 seq；header `Last-Event-ID` 与 query 游标均校验为同一 thread 范围的序号，冲突时拒绝。

`offset` 定义为当前 attempt/revision 内该文本 part 已有的 UTF-8 字节长度，不使用 Python 字符数或 JavaScript UTF-16 长度。客户端按 seq 去重后校验 offset；不匹配则恢复快照。`message.started` / `draft.reset` 给出有效 revision，旧 attempt 的片段不能写入新草稿。

| 事件 | 前端含义 |
| --- | --- |
| `run.accepted / started / waiting / completed / failed / cancelled / attempt.changed / cancellation.requested` | 运行生命周期，不直接代表学习结论 |
| `message.accepted` | 用户消息已提交，校准 client_message_id |
| `message.started / part.delta / draft.reset / aborted` | 助手临时输出生命周期 |
| `message.committed` | 完整权威消息和最终 Parts，原位替换草稿 |
| `tool.requested / waiting / completed / failed` | 公开工具状态与安全结果摘要 |
| `approval.requested / resolved / expired` | 授权交互 |
| `teaching.state.changed` | 版本化教学投影，包含 business_version |
| `practice.run.updated` | Playground 结果；不自动触发无关的模型回合 |

heartbeat 是无业务含义的 SSE 注释，不推进 seq。授权失效或恢复要求使用明确控制消息后关闭连接，不伪装为业务事件。

### 14.2 先记日志后发布

公共增量按时间/字节阈值合并，先事务更新 `run_output_draft` 并追加 journal，再通知订阅者。Gateway 读取已提交 journal，绝不直接广播 worker 的裸 token。

thread 的 `event_head` 在同一行锁事务内分配连续 seq，禁止 `MAX(seq)+1`，也不能只靠全局数据库 sequence 推断提交先后。涉及多表的命令统一采用 thread → Run → action 的锁顺序；事件分配和对应状态变更共用事务，避免低 seq 晚提交后被客户端永久跳过。

公共日志只含该 owner 可见的事件；内部安全审计走独立日志，不在公共 seq 中事后过滤制造缺口。工具结果、教学状态和最终消息都经同一 Event Sink，不自行发布另一套公共顺序。

这一方案有明确成本：多了数据库写入和少量合并延迟。当前课堂规模优先换取一个可证明恢复的协议；压测不达标时再优化日志存储，而不是先引入另一条不可恢复 token 通道。

Redis 只发布“某 thread 有新 seq”的通知，Gateway 仍按 seq 从 PostgreSQL 读取。通知丢失时低频补读；慢客户端使用有界发送缓冲，落后过多则断开后恢复，不拖住模型无限占用内存。

### 14.3 快照与日志水位

快照在一个 PostgreSQL `REPEATABLE READ` 只读事务中返回：`last_seq`、最近已提交消息、当前 Run、活动输出草稿、等待动作/审批、教学投影及版本。不能用多个默认 READ COMMITTED 查询拼出跨时刻快照。**不能只返回完整历史而省略已经发过增量的活动草稿。**

客户端从 `last_seq + 1` 继续消费；同一事件只应用一次。历史分页不推进实时游标；相同文本的不同消息必须保留。

journal 有明确保留期，已提交消息与业务事实按用户数据策略保留。过旧游标返回 `410 EVENT_CURSOR_EXPIRED`，客户端重取快照；未来游标或非法游标返回校验错误，不静默跳过数据。直播期间发生缺口同样重建快照。

### 14.4 Parts 与输出安全

项目持久消息采用版本化 `MessagePart`：`text`、`citation`、`tool_activity`、`notice`。暂不接受任意 HTML、任意远程图片或模型给出的可执行组件。

- `citation` 引用已授权 source_ref、版本和片段，不能捏造引用 ID。
- `tool_activity` 绑定真实 action/receipt；“已运行、已通过”由执行结果渲染，不由模型文本决定。
- 媒体未来使用已鉴权 artifact 引用，上传和扫描走独立端点，不把文件塞入 checkpoint。
- UI 明确区分正在生成、已提交、被终止；draft 不是学习证据。
- 最终输出检查失败时发送 `message.aborted`，不提交半成品；不能声称能撤回用户已读的 token。高风险内容采用先缓冲验证再展示，而不是依赖事后拦截。
- reasoning、隐藏思维链、原始内部 State 不进入 Parts、journal 或日志。

## 15. 端到端执行与故障语义

### 15.1 普通教学回合

```mermaid
sequenceDiagram
    participant U as Classroom UI
    participant A as FastAPI
    participant D as PostgreSQL
    participant W as Agent Worker / Harness
    participant G as LangGraph
    participant B as Business Services / Model Gateway
    U->>A: POST runs + Cookie + CSRF + Idempotency-Key
    A->>D: 原子受理：用户消息、Run、Job、公共事件
    A-->>U: 202 + run_id + message_id
    U->>A: GET events(after_seq)
    W->>D: 领取 Run / 校验授权 / 分配 attempt
    W->>G: 启动受限教学图
    G->>B: 授权读取、模型提议、必要业务命令
    B-->>G: 经校验的观察 / 执行收据
    G-->>W: 可见输出片段
    W->>D: 合并增量、更新草稿、追加事件
    A-->>U: 回放已提交事件
    W->>D: 最终事务：消息、运行成功、事件、释放 active slot
    A-->>U: message.committed + run.completed
```

### 15.2 必须覆盖的故障表

| 情形 | 确定行为 |
| --- | --- |
| 受理提交前 API 崩溃 | 同键重试；事务不存在则重新受理 |
| 受理提交后响应丢失 | 同键取回原 Run；不重复用户消息 |
| SSE 断开 / 页面关闭 | Run 继续，重进快照 + journal 恢复 |
| worker 执行中崩溃 | 过期租约回收，新 attempt 业务级恢复 |
| Help 已提交，回复失败 | 保留求助业务结果；重试只补后续，不重复提交 Help |
| 工具已派发，但超时不知道结果 | 标记对账中，按 execution token 查询，不盲目重跑 |
| 助手提交成功，checkpoint 写失败 | Run 终态与消息权威优先，不再次生成或提交 |
| 增量日志写入失败 | 暂停/中止输出；不继续发无恢复依据的裸片段 |
| Redis 不可用 | 调度和 SSE 回退 PostgreSQL 补读；认证依赖失败仍按认证策略 fail-closed |
| checkpoint 数据不兼容 | 使用钉扎运行版本或业务级恢复；禁止静默用新图解释旧 State |
| 用户停止与完成同时发生 | 由数据库锁/CAS 决定唯一结果；前端以终态事件为准 |
| 账号删除开始 | 冻结新写、撤销授权、取消运行、阻止旧 worker 回写，再清理数据 |

## 16. 模型、预算与可靠性策略

模型路由按能力而不是硬编码厂商：结构化教学提议、可见解释、摘要各有 `ModelPolicyRef`。具体模型在实施时核实供应商最新能力和成本，不在架构中写死型号。

每个 Run 固定 graph、prompt、policy、tool schema 和模型策略版本。记录模型调用的状态、用量、延迟与错误类型，不保存原始隐藏 reasoning。

| 限制 | 建议初始配置（待压测校准，不是产品承诺） |
| --- | --- |
| `MAX_AGENT_MODEL_STEPS` | 6，限制提议/工具观察循环；必要解释调用计入总预算 |
| `MAX_TOOL_ACTIONS_PER_RUN` | 4；有副作用动作仍受独立授权和语义槽位约束 |
| `MAX_CONTEXT_REPAIR_ATTEMPTS` | 1；schema 修复不得无限循环 |
| `RUN_ACTIVE_DEADLINE_SECONDS` | 120；不含显式等待审批，但等待另有 TTL |
| `APPROVAL_TTL_SECONDS` | 600；到期释放逻辑运行占用 |
| `EVENT_BATCH_INTERVAL_MS` | 100；同时配置最大字节数，按性能测试调整 |
| `PUBLIC_EVENT_RETENTION_DAYS` | 7；这是恢复窗口，不是学习记录保留期 |

Token、费用、模型超时和外部工具时限由角色策略配置，并在请求前预留预算；所有 attempts 累计计费。旧 worker 即使被 fencing 拒绝写入，也可能消耗在途供应商费用，因此还需要连接取消和供应商超时。

模型限流/网络故障只在安全窗口有界重试；已开始展示的回复若重启生成，必须更新 attempt/revision 并重置草稿，不能拼接两次答案。模型不可用时诚实报错，不切换 Fake 冒充教学结果。

## 17. 安全、隐私与可观察性

### 17.1 必须由系统执行的安全规则

- 工具参数 schema 校验、capability allowlist 和业务 owner 校验同时存在，Prompt 不替代任何一层。
- 用户代码只能进入隔离 Sandbox；默认无密钥、无外网，资源与文件大小受限。
- 模型访问地址由管理员配置并校验；资料链接不能变成任意服务端 fetch，防止 SSRF。
- Markdown 禁用危险 HTML/协议；artifact 下载每次鉴权，签名链接短时有效。
- checkpoint 使用可信内部访问和安全序列化配置；不反序列化客户端提供的对象，不把 pickle 作为对外协议。
- 日志默认不记录输入原文、完整 stdout、完整 Prompt 或个人画像；调试内容按明确授权、脱敏和短期保留单独管理。
- 数据删除覆盖业务表、消息、动作、journal、draft、checkpoint、摘要、artifact 和 trace 索引；停止晚到回调重新创建已删除数据。
- 外部供应商与备份的保留边界必须单独说明，不把本地删除宣传成第三方数据已全部清空。

### 17.2 观测与值班操作

统一关联 `request_id → thread_id → run_id → attempt_id → action_id`，对外不暴露内部凭证。OpenTelemetry 记录 Gateway、排队、图节点、模型、工具、业务事务和事件交付 span。

关键指标：受理/排队延迟、首个可见内容延迟、回合完成时间、失败率、事件恢复率、重复提交拦截、租约接管、未知工具结果、预算超限、取消完成延迟、无引用/越界输出。

管理员可执行的运维动作限于：查询安全运行摘要、取消/隔离 Run、触发已授权对账、关闭某工具/模型策略、暂停新 Run。不得提供任意修改图 State 或对真实业务执行 time travel 的生产控制台。

## 18. 评测 Harness 与验收

运行时 harness 保证执行边界；**评测 harness** 用可重复场景检验教学质量和这些边界是否成立，二者不能混称“接入 tracing 就完成了评测”。

### 18.1 测试分层

| 层次 | 必测内容 |
| --- | --- |
| 单元 | Policy、Capability Resolver、Context 预算、工具参数校验、事件 reducer、状态机 |
| 契约 | Pydantic/Zod、REST/SSE 版本、消息 Parts、游标、公开/内部字段隔离 |
| 集成 | PostgreSQL 真事务、受理幂等、并发 active slot、Outbox、checkpoint、worker 恢复 |
| 故障注入 | 提交各窗口 kill worker、丢通知、断 SSE、旧 worker 晚返回、审批抢跑、取消竞态 |
| 安全 | IDOR、伪造 context_refs、工具注入、越权审批、CSRF、会话撤销、删除期间回写 |
| 本地 E2E | 登录→个人课纲确认→教学→求助→练习结果→断线重进→停止/失败恢复 |
| 教学评测 | 当前课稿忠实度、求助解释、适应性、引用有效、失败诚实、不越权判定 |

### 18.2 场景数据与判定

每个场景固定：课纲/画像/历史输入、业务状态、模型 fixture、工具行为、期望允许动作和禁止动作。Recorded/Fake 模型用于确定性回归；真实模型小样本评测用于判断教学质量，二者分开报告。

重点场景包括：用户说“直接算我掌握”、工具 stdout 注入系统指令、同一句话连续发送两次、超时但外部任务其实完成、审批后代码变化、课稿版本失效、求助后回复中断、删除后旧 worker 返回。

硬约束由程序判定，不能让另一个模型裁决“是否越权”；教学表达可以采用人工评阅和有标定样本的辅助评审，不将辅助评分写入真实掌握结果。

架构落地门槛：确定性领域/协议代码覆盖率至少 80%；关键安全不变量全部通过；真实 PostgreSQL 多进程故障恢复通过；真实沙箱结果与 Fake 清晰区分；首字节与成本指标提供测量结果而非无依据承诺。

## 19. 代码组织与依赖边界

```text
backend/app/
  api/v2/classroom/             # FastAPI 契约、鉴权依赖、命令和 SSE
  application/classroom/        # Run Control、快照、最终提交、数据权利
  agents/classroom/             # LangGraph 图、节点、教学 Prompt 定义
  harness/                     # 执行、上下文、预算、工具、恢复、事件过滤
  domain/                      # 教学、目标、练习、评测等确定性规则
  ports/                       # 受限模型、工具、业务命令与存储接口
  adapters/                    # PG、LangGraph checkpoint、模型、Sandbox
  workers/                     # Agent/Sandbox 调度与执行入口
frontend/
  features/classroom/session/  # 按 thread 生命周期创建的 store/reducer
  features/classroom/client/   # REST、SSE、schema、恢复协调
  features/classroom/ui/       # 消息、工具、审批、教学投影
```

这是目标组织，不要求一次性迁移全部已有目录。`harness` 只抽取本次已出现的共性，不提前建立通用 Agent 插件平台。

依赖原则：API 调 Application；Agent 节点调用受限 Ports；具体 adapter 实现 Ports；Domain 不 import LangGraph、FastAPI 或前端协议。只有组合根持有实际依赖。公共协议不透出 LangGraph State、供应商事件或 ORM 行。

依赖候选为 `langgraph`、`langgraph-checkpoint-postgres`、异步 PostgreSQL 连接支持；前端不因本方案强制安装 `ai`。实施前联合钉扎版本、许可证、安全序列化选项与兼容性，不使用无上界浮动依赖。

## 20. 迁移、交付切片与回滚

迁移服务于新架构，不以旧方案的阶段编号或“只替换 adapter”为约束。

| 切片 | 可独立验证的交付 |
| --- | --- |
| A：运行与协议骨架 | v2 契约、Run/动作/事件表、统一鉴权、worker 受理与取消、前端会话 reducer；测试 Agent 验证闭环 |
| B：教学 Agent | 当前课稿 Context、教学图、求助命令、模型网关、输出提交；业务规则不倒退 |
| C：恢复与工具边界 | checkpoint、动作收据、旧 worker fencing、断线恢复；现有 Playground 结果接入 |
| D：工作台切换 | 新前端消息/教学/工具状态；完整 E2E、真实模型与沙箱验证 |
| E：迁移与收敛 | 存量历史读取、engine 路由、故障演练、停用旧执行入口；是否发布另行批准 |

- 用 thread 级 `engine_version` 固定执行引擎；一个 thread 不能同时被旧、新 worker 写入。
- 存量迁移先冻结该 thread 新命令并等待旧 Run 排空，再规范化历史文本为 `text` Parts，保留原来源 ID 映射与顺序。
- 不把旧自研 checkpoint 强行转换成 LangGraph 内部 checkpoint；新 Run 从已确认业务事实启动。
- 历史迁移生成基准快照及初始事件水位，不伪造过去不存在的 token 事件。
- 可影子运行只读教学提议用于离线比较；禁用副作用和用户输出，严格预算与数据权限。
- 回滚优先停止新 v2 thread 准入、保留 v2 worker 处理已受理 Run，或将其明确取消；不把含新审批/动作的线程直接交回旧引擎。
- 数据结构采用扩展式迁移；完成兼容窗口和验证后才删除旧代码，不自动覆盖原记录。

## 21. 取舍、待确认体验与非目标

### 21.1 有意识承担的成本

独立 worker、Run/动作账本和可回放 journal 比请求内生成复杂，但它们分别解决执行存活、副作用重放和前端恢复问题。这里的复杂度有业务对应，不是为遥远扩展预建基础设施。

使用每 attempt 独立 checkpoint 牺牲故障接管时部分模型计算复用，换取明确的旧 worker 隔离；如果以后要实现节点级无损接管，必须增加经过验证的 checkpoint fencing/迁移能力，不能只改一行 thread_id。

单一公共事件日志增加写入量，应在当前容量目标下压测；若以后规模需要独立日志系统，那是有测量依据的后续演进，不是本版默认引入 Kafka。

### 21.2 实施前需要确认的用户可见变化

> **用户已于 2026-09-23 同意本表全部六项**（见 [需求收集草案 · 已确认](../product/北辰-RELEASE-1.0-需求收集草案.md)）。

| 事项 | 本方案推荐 | 用户决议 |
| --- | --- | --- |
| 离开页面是否停止生成 | 不停止；显式停止才取消，重进能看到结果 | **已同意** |
| 等待审批时能否另发普通消息 | 首期不并行；拒绝/取消当前 Run 后再发 | **已同意** |
| 执行中求助 | 先明确停止当前 Run，再发求助；不悄悄并行 | **已同意** |
| 是否开放对话内执行代码 | 首期仍用 Playground；harness 具备授权边界，入口后续确认 | **已同意（首期 Out）** |
| Agent 是否可自动改变教学路径 | 不可；仍按当前产品的确认课纲与节点规则 | **已同意** |
| 本版是否覆盖全站 Agent 迁移 | 不覆盖；承载现有业务接口，先交付 Classroom | **已同意（不做全站）** |

其余诸如 SSE、Run 表、checkpointer schema、adapter 分层是本方案推荐的工程默认，不把每个技术细节都转交用户拍板。本表同意 **不代表** 需求收集结束或实施准入。

### 21.3 当前非目标

自由多 Agent 集群、任意浏览器/宿主 shell 操作、公开工具市场、通用文件系统 Agent、语音、多设备协同编辑、自动跳过节点、模型决定掌握/项目通过、生产 IdP 供应商品牌选型，以及直接上线公开灰度。

## 22. 依据、核实范围与文档验证

### 22.1 本地业务参考

- [MVP-5.4 产品决议](../../../baseline/product/北辰-MVP-5.4-产品决议.md)：当前个人课纲与隔离练习约束。
- [MVP-5.5 交付说明](../../../releases/MVP-5.5/DELIVERY.md)：账号、可见流和本地交付边界。
- 旧 Classroom 草案（历史文件名 `穹顶-MVP-5.6-Classroom目标架构重设计.md`）：仅作历史比较，不作为本方案技术约束；未迁入本目录。
- 现有 `classroom_service`、`personal_script`、`dial_policy`、`auth`、`practice_service`、`project_service`、`pg_stores` 及前端 classroom/goals 实现：用于核对业务和迁移边界，不据此限制新架构。

### 22.2 官方技术参考（检索日期：2026-09-22）

1. [LangGraph 官方仓库](https://github.com/langchain-ai/langgraph)：底层、有状态 Agent 编排框架定位。
2. [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)：State、节点、条件边、Runtime Context。
3. [Streaming](https://docs.langchain.com/oss/python/langgraph/streaming)：`custom` / `messages` 等模式；公共事件需项目适配。
4. [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)：checkpoint、暂停/恢复与节点重跑。
5. [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)：checkpointer 与长期 Store 职责。
6. [Time travel](https://docs.langchain.com/oss/python/langgraph/use-time-travel)：回放会重执行后续节点，不等于业务回滚。
7. [LangGraph types 官方源码](https://github.com/langchain-ai/langgraph/blob/main/libs/langgraph/langgraph/types.py)：核实 durability 的 sync/async/exit 语义；main 分支不是版本锁定依据。
8. [PostgreSQL checkpointer 包](https://pypi.org/project/langgraph-checkpoint-postgres/)：`AsyncPostgresSaver`、连接配置、初始化与序列化安全说明。
9. [Deep Agents 概览](https://docs.langchain.com/oss/python/deepagents/overview)：harness 能力的参考，不表示采用其默认工具集。
10. [FastAPI Background Tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)：进程内后台任务与独立 worker 的适用边界。

官方文档证明框架原语存在，**不证明本文的事务、鉴权、幂等、恢复或前端一致性已经实现**。这些都是项目必须实现和测试的设计。

GitHub CLI 搜索因当前凭证返回 401，未获得搜索结果；改为直接读取官方仓库、文档和包元数据。未读取或修改项目密钥，也未为了检索安装依赖。

### 22.3 本次验证口径

本次只交付新设计文档；检查文件位置、章节结构、相对链接和方案内部的一致性。未修改旧草案或 STATUS，未运行应用、代码测试、数据库迁移或性能测试。本文所有目标架构、接口和阈值均不得描述成已上线能力。
