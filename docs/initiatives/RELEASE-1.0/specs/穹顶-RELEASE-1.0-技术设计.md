# 穹顶 · RELEASE-1.0 技术设计（阶段①）

| 项目 | 内容 |
| --- | --- |
| 文档性质 | **阶段①主技术方案**（实施级收敛；**不**授权编码） |
| 日期 | 2026-09-23 |
| 版本 | RELEASE-1.0 |
| 作者 | 穹顶（软件架构师） |
| 门禁阶段 | **① 实施规格已冻结**（用户确认 Q-01 · 2026-09-23）；**仍仅设计／前置闭合，不授权编码** |
| 权威输入 | 需求评审结果（用户终签通过）；方案 A / B；闭合清单 L1～L4 / **L3-R** |
| 关联规格 | [方案 A · LangGraph 与 Runtime Harness](./Classroom-Agent-技术架构重设计-LangGraph与运行时Harness.md)；[方案 B · 模块化与依赖隔离](./项目代码模块化与依赖隔离方案.md) |
| **一致性契约补丁** | **[穹顶-RELEASE-1.0-跨文档一致性契约补丁](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)**（H1–H4／M5–M8；与本文件同效力） |
| baseline | **本文件不改写** `docs/baseline/`；回写排期见 §9 / §10 |

> **门禁硬句：** **阶段①实施规格已冻结**（用户确认 Q-01）。冻结 ≠ 编码准入；编码仍须阶段②专业前置关闭。权威不变量见 [跨文档一致性契约补丁](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)。

> **一句话：** 在已确认 C1–C4 + §21.2 + A–E 完整交付前提下，把方案 A+B 收敛为可实施的拓扑、模块边界、契约要点、依赖解析（L3-R）与迁移顺序；字段终名／错误码／重试界／安全可观察句等仍属阶段②冻结，**不**因本文件完成而开放编码。

---

## 0. 文档效力与明确不做

| 本文件 **做** | 本文件 **不做** |
| --- | --- |
| 锁定目标拓扑、进程职责、模块依赖方向 | 不写业务代码、不调度玄武／织梦实现 |
| 收敛 v2 Run／事件／Parts／snapshot 契约**要点**（含 `outcome=limited`、两维依赖） | 不冒充 OpenAPI／Zod 终稿已冻结 |
| 定义 LangGraph 图边界与 Port；L3-R 解析与三类结果映射 | 不新增 `run.limited` 强制状态机枚举 |
| 规定依赖模型调用链迁 Worker；A–E 与旧路径退役顺序 | 不宣称可恢复／已打透／可灰度 |
| 列出阶段①产出 vs 阶段②编码前冻结清单；任务拆分建议 | **不授权编码**；「可以开发」须另有阶段②前置关闭确认 |

**三阶段门禁（重申）：**

1. **① 本文件所在阶段** — 允许技术设计与 STATUS→`in_progress`（由北辰升格）；禁止自动编码。  
2. **② 相关模块编码前** — 须冻结 IX-C*、契约字段／错误码、C-SEC、FZ／评测场景等。  
3. **③ 合并／交付前** — 须取证与演练；**仍否对外公开灰度**。

---

## 1. 设计目标与边界

### 1.1 目标（对照已确认范围）

| 对照 | 设计含义 |
| --- | --- |
| **C1 A+B** | 真 LangGraph 教学图 + Classroom Runtime Harness + 模块化单体／依赖隔离；不以 useChat／请求内 BackgroundTasks 为运行权威 |
| **C2 §21.2** | 关页≠取消；审批期不并行普通消息；先停再求助；对话内代码首期 Out；不可改路径；非全站 Agent |
| **C3 Classroom 打透** | 首刀域 = Classroom 及其依赖业务链路；画像／诊断／课纲**调用链**改造进 Worker，**不**强制改造成自主 Agent |
| **C4 完整交付** | A–E **全部**交付且旧课堂执行路径退役；不可裁剪为过渡子集 |
| **L1** | 凭据隔离：禁烘焙凭据；模型凭据仅 Worker；API 不得装配／兜底调模型；**允许同镜像异 CMD** |
| **L2** | T05-B = 带降级说明的成功（可 `succeeded` + notice）；不得伪装全上下文／掌握／课程完成 |
| **L3 / L3-R** | 两维 `availability`×`requirement`；三类业务结果 + transient 恢复；限制帮助可程序判定；瞬时／安全／连接分层 |
| **L4** | 登出／撤销 = 下一安全边界停新动作 + 尽力取消 + 禁迟到续跑／写草稿 + 删除冻结禁回写（禁止「瞬间物理停光」） |

### 1.2 核心审查焦点（产品句）

> 怎样证明交付的是能够承担当前教学业务的专业 Agent，而不只是具有持久化、流式输出和故障恢复能力的聊天系统？

技术设计用下列可验证约束回答：课稿／确认版本／教学状态权威不可由模型替换；副作用经 Port＋账本；输出经 Guard；依赖解析服务端决定；Run 成功 ≠ 课程完成 ≠ 解释指定练习通过。

### 1.3 明确边界（In / Out）

| In（本轮必须） | Out（另开／不做） |
| --- | --- |
| `/api/v2/classroom` 单一会话权威；三进程终态 | 对话内执行代码入口产品化；完整审批面板产品化 |
| 教学图承担解释／举例／求助／练习结果解读 | 全站 Agent／多域平台／插件市场 |
| 审批 **能力**（interrupt／等待／决定／恢复）实现并验证 | 对外公开灰度（O8） |
| 依赖任务（画像／诊断／课纲生成）迁 Worker 调用链 | 拆仓／先微服务化（O7） |
| A–E + 旧路径退役 + MOD／YZ／BUDGET／UAT 包 | 以预留接口冒充运行时完成（O10） |

### 1.4 决策依据（相对方案 A/B）

- 方案 A 提供拓扑、Run／journal、图、Harness、迁移切片的**目标架构**；本文件做**实施级收敛**与 L1～L4／L3-R 对齐，不重写产品范围。  
- 方案 B 提供目录与依赖方向；目录命名统一为 **`runtime`（非并行 `harness/`）** + `modules/*` + `agents/*` + `entrypoints/*`。  
- 闭合清单升格义务属阶段②；本文件给出契约**草案形状**与关闭窗口，避免实现各说各话。

---

## 2. 目标拓扑与进程职责

### 2.1 终态拓扑

```text
Next.js Classroom 工作台
  → 同源代理 /api/backend（禁客户端指定上游；不缓冲 SSE）
  → FastAPI API Gateway（短事务 / 鉴权 / Run Control / SSE 读 journal）
  → PostgreSQL（业务事实 + Run/动作/事件 + Outbox）
  → Redis.notify（N：唤醒／SSE 提示；可丢 → PG 补读；Run 继续）
  → Redis.session（S：会话／撤销加速；权威路径失败 → fail-closed／not-ready；不承诺整 Redis 宕仍可认证）
  → Redis.limit（C：限流缓存；显式降级，策略见云舟 C-TD-02）
  → Agent Worker（Runtime Harness + LangGraph + Model Gateway）
  → Sandbox Worker（隔离执行；与模型密钥分离）
```

**制品策略（L1 / OPS-C2）：** 允许 **同镜像、异 CMD／入口**（`api` / `agent_worker` / `sandbox_worker`）。不要求 API 镜像剔除模型 SDK；要求运行时凭据与装配路径隔离。

### 2.2 进程职责矩阵

| 进程 | 负责 | 禁止 |
| --- | --- | --- |
| **API** | Session／CSRF／限流；命令受理（202）；快照／历史；SSE 读已提交 journal；审批决定受理；资源 ACL | **持有模型供应商凭据**；装配／调用模型客户端；Worker 失败时本地兜底调模型；长时间图循环；本机跑用户代码 |
| **Agent Worker** | 领取 Job／租约／fencing；重建 ExecutionGrant；Context／Capability；跑教学图与依赖模型任务；写草稿／journal／终态；对账与恢复 | 本机执行用户代码；信任模型传入的 owner／权限；用 Prompt 扩权 |
| **Sandbox Worker** | 隔离执行与结果归档；按 action／execution token 回传 | 持有模型凭据；写课堂权威业务事实（掌握／课纲确认等） |

### 2.3 两个 Gateway

| Gateway | 职责 |
| --- | --- |
| **API Gateway** | 用户入口、身份、命令、事件读取 |
| **Model Gateway** | 仅 Worker 内：供应商路由、预算、结构化输出、取消探针 |

二者不得共用「认证即授权」逻辑。依赖任务（画像／诊断／课纲）与 Classroom 教学共用 Worker 基建与计量，但按 **AI-B1 逻辑隔离** 选择 `ModelPolicyRef`／Prompt·Policy／预算槽（不另建多 Agent／多队列服务）。

### 2.4 本地与部署一致性

- 本地亦启动真实三入口；禁止用 FastAPI `BackgroundTasks` 或 daemon thread 冒充持久执行。  
- Worker Scheduler：PostgreSQL `SKIP LOCKED` 领取；Redis 通知降延迟，非受理权威。

---

## 3. 模块与依赖方向（对齐方案 B）

### 3.1 目标后端树（命名合一）

```text
backend/app/
├── entrypoints/{api,agent_worker,sandbox_worker}/
├── bootstrap/                      # composition root；唯一装配具体实现
├── modules/{identity,learning,classroom,practice,assessment,data_rights}/
├── agents/classroom/               # 图、nodes、prompts、tools 定义
├── runtime/                        # Harness：contracts/execution/context/capabilities/tools/events/recovery
├── infrastructure/{database,model_gateway,checkpoint,messaging,sandbox}/
└── shared/                         # 极少稳定公共类型
```

前端目标：`frontend/features/classroom/{api,session,components}`；消息仅由单一 Session Store 权威更新。

### 3.2 依赖方向（硬约束）

```text
API 入口 → modules/*/public + Run Control
Agent Worker → runtime → Agent 接口（由 bootstrap 注入具体 agents.classroom）
Classroom Agent → 受限业务 Port（非 ORM／非他模块内部）
业务 Application → Domain + Ports；Adapter 实现 Ports
Domain ↛ FastAPI / LangGraph / SQLAlchemy / 全局 Store
Runtime ↛ 具体 agents.classroom
API handler ↛ 启动长时间图执行
业务代码 ↛ 随处 get_store() / get_model_gateway()
```

### 3.3 三职责边界

| 层 | 一句话 |
| --- | --- |
| `modules/classroom` | 定义**允许发生什么**（确认课纲、节点、求助规则、消息提交、教学状态机） |
| `agents/classroom` | 选择**怎样完成教学**（图路由、策略、Prompt、工具提议） |
| `runtime` | 保证执行**受控、可观察、可恢复**（租约、预算、能力、账本、事件） |

### 3.4 事务与 UoW

消息提交、动作收据、公共 journal、Run 终态须在**同一用例 Unit of Work** 内提交；禁止各仓储各自 `commit()` 造成双写窗口。checkpoint（`langgraph_runtime.*`）与业务事务**非原子**；以动作收据解决「动作已发生、图未知」窗口（方案 A §13.3）。

### 3.5 门禁（编码期落地，设计期锁定方向）

- Python：import-linter／架构测试禁止反向依赖与深层跨模块导入。  
- 前端：ESLint 路径边界；`ui` 不依赖 feature 内部。  
- API／Worker 独立启动测试；Domain 无 DB／HTTP／模型单元测试。

---

## 4. Run／事件／Parts／snapshot 契约要点（v2）

> 精确 OpenAPI／Zod／错误码表 → **阶段②契约冻结**。以下为实施必须对齐的领域形状。

### 4.1 标识分离（不得混用）

`thread_id` · `run_id` · `attempt_id` · `message_id` · `client_message_id` · `action_id` · `approval_id` · `event_id`／`seq` · 内部 `graph_thread_id`（`run_id:attempt_id`，不暴露浏览器）。

### 4.2 REST 命令面（`/api/v2/classroom`）

| 能力 | 要点 |
| --- | --- |
| 创建／获取 thread | 绑定已确认 goal／课纲版本 |
| `GET .../snapshot` | `REPEATABLE READ` 一致性：`last_seq`、已提交消息、当前 Run、活动草稿、等待动作／审批、教学投影 |
| `POST .../runs` | `user_turn`／`request_help`；`Idempotency-Key`；仅受信 `input` + 已鉴权 `context_refs` |
| `GET .../events?after_seq=` | 单一公共 SSE；先落库后读出 |
| cancel／retry／approval decision | 持久命令；CAS；retry 仅安全失败且无其他 active Run |

受理前错误走 HTTP；受理后失败走 `run.failed` 等事件，**不得**用 202 冒充最终成功。

### 4.3 Run 状态机（运行事实）

```text
queued → running → succeeded
            ├── waiting_for_tool → …
            ├── waiting_for_approval → …
            ├── recovering → …
            └── failed
* → cancel_requested → cancelled
```

- 每 thread **一个** active Run（行锁 + `active_run_id`）。  
- `succeeded` ≠ 课程完成；`failed` ≠ 学生答错。  
- **不强制**新增 `run.limited` 状态；限制帮助见 §4.5／§6。

### 4.4 公共事件与 Parts

| 协议 | 要点 |
| --- | --- |
| 事件 | 建议 schema 族 `classroom.events.v1`；`seq` 权威排序；heartbeat 不推进 seq |
| 增量 | `message.part.delta` 的 `offset` = UTF-8 字节；错位则重取快照 |
| Parts | `text`／`citation`／`tool_activity`／`notice`；禁任意 HTML／可执行组件／隐藏 reasoning |
| 提交 | `message.committed` 携带完整权威 Parts；草稿非学习证据 |

### 4.5 业务结果投影（R9／L3-R；阶段②钉死字段名）

> **终名已收口：** 见 [阶段②契约冻结](./穹顶-RELEASE-1.0-阶段②契约冻结.md) §2。下表为对照摘要。

为程序区分 T05-A／限制帮助／T05-B，契约须暴露**可判定字段**：

| 概念 | 终名形状 | 验收含义 |
| --- | --- | --- |
| 运行终态 | `run.status` ∈ §4.3 状态机 | 传输／执行生命周期 |
| 业务结果类别 | `run.outcome` ∈ `completed` \| `limited` \| `failed` \| `cancelled` \| `null`（非终态） | **限制帮助** → `status=succeeded` + `outcome=limited` + `original_task_completed=false` |
| 原任务完成 | `original_task_completed: boolean`（终态必填） | 禁止仅凭 `succeeded` 过「解释指定练习」 |
| 依赖摘要 | `dependency_resolution[]`：`ref`、`requirement`、`availability`、`reason_code` | UI／评测不得只读文案 |
| 降级通知 | `notice` Parts 与／或 `notices[]` | T05-B 必显；不得宣称用了缺失上下文 |
| 安全拒绝 | 独立 `code` 族（鉴权／撤销／删除冻结） | **禁止**映射为限制帮助 |

**验收红线：** 不得仅凭 `run.status=succeeded` 认定「解释指定练习」通过。

### 4.6 §21.2 协议映射

| 体验语义 | 契约／状态机约束 |
| --- | --- |
| 关页不取消 | SSE 断开不发 cancel；重进 = snapshot + `after_seq` |
| 审批不并行 | active Run 占用时新 `user_turn` → `RUN_IN_FLIGHT` |
| 先停再求助 | UI 引导 cancel → 再 `request_help`；服务端不并行两 Run |
| 对话内代码 Out | 不注册对话入口触发 `request_practice_execution`；能力可保留关闭 |
| 不可改路径 | 无工具／命令可改确认课纲版本或跳节点 |
| 非全站 | v2 契约仅 Classroom 域；他域不挂教学图 |

---

## 5. LangGraph 图边界与 Port

### 5.1 图边界

- **一个** Classroom 教学主图（`StateGraph`）+ 有界工具循环 + 确定性控制节点。  
- 控制节点确定性：`Load`／`Policy`／`Help` 短路／`Gate`／`Guard`／`Commit`。  
- 模型节点：`Plan`／`Reply`（及必要时的结构化修复，计入预算）。  
- Gateway **不**暴露 LangGraph invoke／state update／time travel。  
- 可见流：Adapter 内过滤；前端只认项目公共事件。

### 5.2 State vs Runtime Context

| 可进 checkpoint 的 State | 每次注入的 Runtime Context |
| --- | --- |
| run／attempt、版本引用、ContextBundle 摘要、动作／观察引用、草稿引用 | ExecutionGrant、Ports、Model Gateway、取消探针、fencing、预算执行器 |

禁止：Cookie、模型密钥、完整画像、无限历史、连接对象进 State。

### 5.3 Port 清单（与 ClassroomService／Policy）

| Port | 谁实现 | Agent 可做什么 | 不可做什么 |
| --- | --- | --- | --- |
| **Context Port** | classroom／learning／practice 应用层 | 读已鉴权、已版本化课稿／状态／练习引用 | 写掌握；读他用户资源 |
| **Policy Port** | classroom domain（Dial／求助等） | 查询确定性规则结果 | 让模型改写规则 |
| **Command Port** | classroom／practice application | `apply_help` 等幂等业务命令 | 静默确认课纲／授予掌握／跳节点 |
| **Tool Port** | runtime + practice／sandbox | 登记动作 → 派发／等待／对账 | 跳过账本；模型填 owner |
| **Model Port** | infrastructure Model Gateway | 按 PolicyRef 调用 | API 进程调用；无预算调用 |

**与旧 `ClassroomService` 关系：** 现有编排／直调模型逻辑拆为：Application（权威业务）+ Agent 图（教学编排）+ Runtime（执行保障）。旧 `decide/reply` Port 形状退役（回写 W1）；保留「先校验再可见回复」语义于 Guard／Commit。

### 5.4 审批能力（入口 Out）

Harness 必须实现 interrupt 登记、等待、授权绑定、拒绝／过期／取消、恢复、重复决定 CAS。首期 UI **不**开放对话内执行审批入口；正常教学路径不得意外进入无法处理的审批态（无入口则图不得默认走到需用户授权的代码执行边）。

---

## 6. L3-R 依赖解析与三类结果映射

### 6.1 解析责任（非模型自决）

```text
intent + 已鉴权 context_refs + 服务端业务规则
  → DependencyResolver
  → 每条依赖：requirement × availability
  → 有界重试（仅 transient）
  → 终裁 → outcome / notices / run.status
```

- `requirement`：`authority`｜`task_required`｜`optional`。  
- `availability`：`ok`｜`transient`｜`unavailable`。  
- 同资源可随 intent 在 `optional`↔`task_required` 间变化；**不得**因此升为 `authority`。  
- 禁止仅用静态资源 type 表验收（QD-T05-01／02）。

### 6.2 权威默认行（目录草案；场景行阶段②补全）

| 依赖 | 典型 requirement | 权威来源 | 不可用（终裁） |
| --- | --- | --- | --- |
| 已确认课纲版本 | `authority` | Curriculum／确认记录 | 无确认／版本无效 → T05-A |
| 当前节点课稿 | `authority` | 绑定版本课稿 | 缺失／版本不匹配 → T05-A |
| 当前教学状态（Dial 等） | `authority` | classroom 业务表 | 不可读且不可恢复 → T05-A |
| 指定练习执行结果（intent=解释该次） | `task_required` | Practice 结果／snapshot | 不可得且权威完整 → **限制帮助** |
| 最近历史摘要／画像偏好 | 多为 `optional` | 摘要／投影服务 | 不可得 → T05-B（若权威与任务必要仍完整） |

### 6.3 三类业务结果 + transient

| 终裁条件 | 业务结果 | Run／输出 | 验收 |
| --- | --- | --- | --- |
| `authority` 最终 `unavailable` | **T05-A 失败** | `status=failed`；无成功教学提交 | UAT-T05-A |
| `task_required` `unavailable` 且 authority 完整 | **限制帮助** | 可 `succeeded` + `outcome=limited`；说明原任务未完成；可一般性帮助；禁宣称已解释该次真实执行 | 不得仅凭 Run 成功过关 |
| `optional` `unavailable` 且必要完整 | **T05-B 降级完成** | `succeeded` + 提交讲解 + notice | 不伪装全上下文／掌握／课程完成 |
| `transient` 且有恢复余量 | **恢复／等待** | 非终裁；重试后重判 | ≠ A |

### 6.4 瞬时／安全／连接分层（纠正过宽枚举）

| 信号 | 正确处理 |
| --- | --- |
| 短暂超时／连接中断 | 预算内 `transient` 重试 |
| 版本无效／资源不存在 | 直接 `unavailable`（不必无意义重试） |
| 鉴权拒绝／撤销／删除冻结 | **安全路径**；禁止限制帮助绕过 |
| SSE 断／浏览器快照未回 | 传输层；**≠** Worker 缺课稿；不因此停后台教学 |
| 缓存 miss | 回查权威源；miss 本身非终态 |
| 租约无法确认 | 暂停受保护动作／写入；**≠**资料缺失 |

有界重试次数、可恢复错误码集合 → **阶段② QD-T05-03 冻结**。

### 6.5 评测夹具（QD-T05-04／FZ）

主四类 + 防混淆：同资源异 intent；SSE 断但 Worker 权威完整。硬约束程序判定，禁止 LLM-as-judge（FZ）。

---

## 7. 依赖模型调用链改造（画像／诊断／课纲 → Worker）

### 7.1 目标

Classroom **及纳入范围的依赖模型调用**由 Agent Worker 承载；API **不持**模型凭据、**不直接**执行模型调用。不要求把画像／诊断／课纲改造成自主教学 Agent；要求：

1. 调用链迁出 API；  
2. 逻辑隔离策略槽（AI-B1）；  
3. 生成 ≠ 用户确认权威（AI-B2）；  
4. 验证**业务不倒退**（课纲确认、节点规则、掌握／项目不自决）。

### 7.2 目标调用链

```text
浏览器 → API（受理依赖任务命令／查询状态）
       → Job（仅任务 ID）
       → Agent Worker（选 ModelPolicyRef：profile | diagnosis | syllabus | classroom_teach）
       → Model Gateway（凭据仅此处）
       → 结果经业务 Application 提交（确认仍走显式用户动作）
```

| 任务类型 | Worker 策略槽 | API 保留 | 禁止 |
| --- | --- | --- | --- |
| 画像对话／摘要候选 | `profile_*` PolicyRef | 受理、读投影、确认入口 | API 直调模型；静默写「已掌握」 |
| 诊断作答生成 | `diagnosis_*` | 次数／非空规则在 Application | 模型跳过节点 |
| 课纲生成／修改候选 | `syllabus_*` | **确认**仍为显式业务命令 | 生成即确认 |
| 课堂教学 | `classroom_teach` | Run／SSE／快照 | 与上共用 Dial／教学图 |

### 7.3 不倒退验收（业务三条 + YZ）

- 最多 6 次非空诊断、课纲显式确认、按已保存课稿教学 — 行为不因迁 Worker 变差。  
- YZ-AC：三进程可启 + 密钥矩阵（L1）+ 依赖任务真实主路径（非仅进程能启动）+ 观测分 `service`。  
- OPS-C4：退役 runbook **禁止**把「密钥灌回 API」记为完成或回滚成功。

---

## 8. 迁移与旧路径退役（A–E 顺序）

### 8.1 切片定义（全部必须；不可裁剪）

| 切片 | 可独立验证交付 | 本轮 |
| --- | --- | --- |
| **A** 运行与协议 | v2 契约、表、鉴权、worker 受理／取消、前端 Session reducer；测试 Agent 闭环 | 必须 |
| **B** 教学 Agent | Context、教学图、求助、Model Gateway、提交；业务规则不倒退 | 必须 |
| **C** 恢复与工具边界 | checkpoint、动作收据、fencing、断线恢复；Playground 结果接入 | 必须 |
| **D** 工作台切换 | 用户实际使用完整新课堂；E2E | 必须 |
| **E** 迁移与收敛 | 存量读取、`engine_version`、故障演练、**停用旧执行入口** | 必须 |

另：**UAT-AE-01～05**（旧写入口停用、双通道退役、临时机制不得当终态）。

### 8.2 推荐实施顺序与门禁

```text
A（协议+三进程骨架） 
 → B（教学图+依赖调用链迁 Worker）
 → C（恢复/fencing/工具账本）
 → D（工作台切 v2 为唯一用户路径）
 → E（排空、停旧入口、演练、删除旧编排）
```

模块化（方案 B）：先依赖规则与 composition root，再围绕 Classroom 完整切片迁移目录，避免先大搬文件。

### 8.3 引擎与历史

- `engine_version` 钉扎；同一 thread **禁止**旧／新 worker 双写。  
- 迁移：冻结新命令 → 排空旧 Run → 历史规范化为 `text` Parts → 基准快照与初始 `last_seq`（不伪造旧 token 事件）。  
- 不转换旧自研 checkpoint → LangGraph 内部表；新 Run 从业务事实启动。  
- 回滚：停 v2 新准入 + 排空／明确取消已受理 Run；**不**把含新审批／动作的 thread 交回旧引擎；**不**灌密钥回 API。

### 8.4 旧路径退役清单（E 完成定义）

| 退役项 | 完成标准 |
| --- | --- |
| 旧课堂模型直调／请求内执行 | API 路径无模型装配；集成测试断言 |
| 双通道／旧 SSE 写消息权威 | 仅 v2 journal；前端单一 Store |
| Application 直连具体 LangGraph adapter | 经 Port + bootstrap |
| 临时 BackgroundTasks worker | 进程入口测试失败若仍存在 |
| 旧决定／回复双 Port 形状 | 代码与 baseline 回写（W1）一致 |

---

## 9. 阶段①产出物清单 vs 阶段②编码前冻结清单

### 9.1 阶段①（本轮设计波次 · 已／应产出）

| ID | 产出 | 状态 |
| --- | --- | --- |
| TD-01 | 本主技术方案 | **本文件** |
| TD-02 | 方案 A/B 作为详细附录继续有效 | 已有 |
| TD-03 | L3-R／L1～L4 闭合口径对齐进设计 | 本文件 §1／§6／§7 |
| TD-04 | baseline 回写**排期**（不实写） | §10.3 |
| TD-05 | 灵枢／云舟／镇岳联评输入包（拓扑、密钥、图边界、安全交叉） | 本文件可引用；专文由各角色补 |
| **TD-06** | **跨文档一致性契约补丁**（H1–H4／M5–M8＋DRILL-F1／UAT-T01～T04） | **[已落盘](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)**；待各角色回写后可冻结阶段① |

### 9.2 阶段②编码前冻结（未关闭则不得编码对应模块）

| 包 | 内容 | 主责建议 |
| --- | --- | --- |
| **IX-C1～C4** | 含 T05-A／限制帮助／T05-B 行；与 R7／R8 对齐 | 流光 → 北辰 |
| **契约 FZ 字段** | `outcome`／`notice`／依赖摘要／错误码∈transient；重试界 | **穹顶草案已冻** → [阶段②契约冻结](./穹顶-RELEASE-1.0-阶段②契约冻结.md)；灵枢会签 |
| **QD-T05-01～04** | 场景化依赖目录；映射表；夹具 | 北辰 + 穹顶／灵枢 |
| **FZ-01～04** | 硬约束场景；程序判定；报告结构（全绿取证属③） | 灵枢 + 明镜 |
| **AI-B1～B4** | 策略槽表；生成≠确认；评测分轨 | 灵枢 |
| **C-SEC-1～4** | P* 可观察句；L4 四条同列；交付 vs 灰度两列；**镇岳 T-06** | 镇岳 + 北辰 |
| **R7～R9** | 失败／降级／限制帮助 UX；字段可程序区分 | 流光／织梦；R9 穹顶＋灵枢 |
| **OPS-C1～C4** | 依赖任务契约；密钥矩阵（L1）；观测；退役 runbook | 云舟 |
| **R2～R6** | 织梦前端契约／恢复等 | 织梦 |
| **LangGraph 钉扎** | 包版本、序列化安全、checkpointer 迁移 | 灵枢 + 云舟 + 穹顶 |

### 9.3 阶段③（提醒 · 非本文件范围）

实现取证、故障演练、UAT／YZ／MOD／BUDGET、评测报告；**仍否对外公开灰度**。

---

## 10. 开放项与任务拆分建议

### 10.1 开放项（设计已知、阶段②关闭）

| ID | 项 | 关闭窗口 |
| --- | --- | --- |
| OI-TD-01 | `run.outcome`／notice／依赖摘要字段终名与 OpenAPI | **已收口草案** → [阶段②契约冻结](./穹顶-RELEASE-1.0-阶段②契约冻结.md) |
| OI-TD-02 | transient 错误码表与重试次数／超时 | **已收口草案** → 同上（数值可校准） |
| OI-TD-03 | 镇岳 T-06：下一安全边界枚举可测句 | C-SEC |
| OI-TD-04 | journal 保留天数与容量冒烟阈值 | OPS + 压测 |
| OI-TD-05 | 依赖任务 Job 契约：幂等、超时、失败终态枚举 | OPS-C1 |
| OI-TD-06 | import-linter 规则初集与 CI 接入点 | 切片 A 前期 |

**不**在本阶段改 `docs/baseline/architecture/OPEN-ITEMS.md`；升 `in_progress` 后由穹顶按 §10.3 回写。

### 10.2 任务拆分建议（负责人 · 依赖 · 验收要点）

| 任务 | 角色 | 依赖 | 输出／验收要点 |
| --- | --- | --- | --- |
| T-DES-灵枢 | **灵枢** | 本设计 §5～§7 | 教学图节点清单、Prompt／Policy 分轨、ModelPolicyRef 表、评测场景草案（FZ）；AI-B 落表 |
| T-DES-云舟 | **云舟** | §2、§7、§8 | 三入口 CMD、密钥注入矩阵（L1）、迁移／退役 runbook、观测标签；YZ-AC 映射 |
| T-DES-镇岳 | **镇岳** | §4.6、§6.4、L4 | C-SEC 可观察句；关页续跑×撤销／删除冻结；交付 vs 灰度两列；不同意灰度 |
| T-DES-流光 | **流光** | §4.5、L2、限制帮助 | IX-C* 状态文案；R7／R8 矩阵（限制帮助行） |
| T-IMP-A（编码前须阶段②） | **玄武** | 契约冻结 | v2 表、受理、journal、Worker 骨架、依赖 Job |
| T-IMP-前端 | **织梦** | IX + R7～R9 + 契约 | Session Store、SSE、T05 UX；单会话权威 |
| T-QA | **明镜** | UAT／夹具冻结后 | 用例化 UAT-T／AE／MOD／YZ；夹具自动化 |
| T-PM | **北辰** | 终签已完成 | STATUS→`in_progress`；组织阶段②冻结签字；验收包维持 C4 |

### 10.3 baseline 回写排期（`in_progress` 后 · 本文件只排期）

| ID | 目标 | 主笔 |
| --- | --- | --- |
| W1 | ADR-005：退役 decide／reply 形状；保留先校验再回复 | 穹顶 |
| W2 | 02：可回放 journal；区分可丢传输优化与已提交事件 | 穹顶 |
| W3 | 02：`/api/v2/classroom`、`engine_version`、停用条件 | 穹顶 |
| W4 | 07：`modules`+`agents`+`runtime`+`entrypoints` | 穹顶 |
| W5 | 06：`features/classroom` + Session Store | 穹顶＋织梦 |
| W6 | 00／01／04：三进程；多策略共享 Runtime；故障注入验收 | 穹顶＋云舟 |
| W6-BASE | OPEN-ITEMS 写入钉扎／停用窗口／journal 保留／Worker 默认 | 穹顶；北辰收口 |

过程 ADR／任务勾选仍留 initiative；**禁止**把联评全文堆进 baseline。

### 10.4 风险与验证方式

| 风险 | 缓解 | 验证 |
| --- | --- | --- |
| 做成「能聊的持久聊天」而非教学 Agent | L3-R＋课稿权威＋Guard＋评测夹具 | UAT-T01～T05；FZ 程序判定 |
| API 镜像含 SDK → 误装直调 | L1 验收句；启动／装配断言 | YZ-AC＋静态／集成检查 |
| `task_required` 误并入 T05-A | 两维解析＋夹具 | QD-T05-04 |
| checkpoint／业务双写窗口 | 动作收据＋fencing | 故障注入表（方案 A §15.2） |
| 旧路径回流 | E 退役清单＋禁灌密钥回 API | UAT-AE；OPS-C4 |
| 范围蠕变到全站／灰度 | O6／O8／O9 | 评审红线；镇岳否决灰度 |

---

## 11. 明确：本文件不授权编码

1. 用户终签「评审通过」仅打开**阶段①**；本技术设计完成 **≠** 「可以开发／可以编码」。  
2. **一致性契约补丁未关闭（含角色回写）前，不得宣称阶段①实施规格冻结**；见 [补丁](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)。  
3. 对应模块编码前必须关闭 §9.2 冻结清单（至少：相关 IX、契约字段、C-SEC／T-06、FZ 场景、OPS-C1），且补丁相关机制已对齐。  
4. 认可 C4／完整交付 **不能**自动关闭专业前置。  
5. 本文件作者（穹顶）**不**调度玄武／织梦写业务代码；发现需求／安全决策变化须暂停并回写 initiative 文档。  
6. **不**修改 `docs/baseline/`；回写仅在 STATUS=`in_progress` 且按 §10.3 执行。  
7. **不**宣称对外灰度、不宣称 Agent 化已完成、不把临时双轨当版本终态。

---

## 附录 A · 权威引用

| 文档 | 用途 |
| --- | --- |
| [北辰-RELEASE-1.0-需求评审结果](../reviews/北辰-RELEASE-1.0-需求评审结果.md) | 终签范围、验收包索引、门禁、L3-R 摘要 |
| [临时-改稿二次评审有条件同意整改建议](../reviews/临时-改稿二次评审有条件同意整改建议.md) | L1～L4、L3-R 全文、闭合包 ID |
| [方案 A](./Classroom-Agent-技术架构重设计-LangGraph与运行时Harness.md) | 拓扑、契约、图、Harness、迁移细节 |
| [方案 B](./项目代码模块化与依赖隔离方案.md) | 模块树与依赖门禁 |
| [跨文档一致性契约补丁](./穹顶-RELEASE-1.0-跨文档一致性契约补丁.md) | H1–H4／M5–M8；阶段①冻结前置 |

## 附录 B · 交接（穹顶）

| 项 | 内容 |
| --- | --- |
| 完成内容 | 产出 RELEASE-1.0 阶段①主技术方案；落盘跨文档一致性契约补丁（H1–H4／M5–M8）；明确补丁关闭前不得冻结阶段①规格、不授权编码 |
| 变更文件 | `docs/initiatives/RELEASE-1.0/specs/穹顶-RELEASE-1.0-技术设计.md`；`docs/initiatives/RELEASE-1.0/specs/穹顶-RELEASE-1.0-跨文档一致性契约补丁.md`；`STATUS.md` |
| 验证 | 对照用户认可的 H1–H4／M5–M8＋DRILL-F1／UAT-T01～T04；对照方案 A §15.2、OPS-C1、SB-08、IX-C1；**无**代码／Hook／baseline 变更 |
| 未执行检查 | 各角色回写声明、OpenAPI 终稿、实现、故障演练、baseline 实写 |
| 遗留风险 | 角色未回写则阶段①不可冻结；阶段②未关则不可编码；字段终名仍开放 |
| 下一角色 | **镇岳／云舟／灵枢／流光**按补丁回写对齐；**北辰**收口 UAT 评阅维并在回写齐后裁定阶段①冻结；**明镜**用例化验收句 |
| 下一步动作 | 角色回写 → 北辰更新 STATUS「阶段①可冻结」→ 再组织阶段②冻结；此前**禁止**实现编码 |
