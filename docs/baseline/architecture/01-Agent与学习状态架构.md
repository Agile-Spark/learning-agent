# Agent 与学习状态架构

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.4.2 |
| 文档状态 | 联评合入（有条件）/ 北辰产品项已拍板（见决议） |
| 作者 | 穹顶（合入灵枢联评；Dial/成本/掌握门禁正文化）；北辰决议指针 |
| 日期 | 2026-09-16 |
| 适用基线 | 交互 5.0 + 3 门人工精修课程 MVP |
| 关联文档 | [00](./00-总体架构设计.md)、[02](./02-API事件与数据架构.md)、[联评-灵枢](../../releases/MVP-5.0/reviews/联评/联评-灵枢-Agent架构.md)、[合入纪要](../../releases/MVP-5.0/reviews/联评/联评合入纪要-穹顶.md)、[北辰决议](../../baseline/product/北辰-产品待确认项决议-2026-09-16.md)、[灵枢-T1.2 画像 Chat 规格](../../releases/MVP-5.0/specs/灵枢-T1.2-画像Chat规格.md) |

## 1. 目标与约束

本方案定义 LangGraph、模型调用、长期学习状态、检索、评测和工具执行之间的确定性边界，并与交互 5.0 对齐：

| 产品页面 | Agent / 状态职责 |
| --- | --- |
| 个人中心 | 读取 Learner Store 画像摘要、积分展示（只读）、徽章投影；画像 Chat 走 Profile 子流程（角色强制与回合契约见 [灵枢-T1.2](../../releases/MVP-5.0/specs/灵枢-T1.2-画像Chat规格.md)） |
| 学习目标 | 目标澄清、诊断、计划草案；仅在用户显式确认后激活课程版本与线程 |
| 课堂（二级） | TEACHING / CHECKING / REMEDIATING 主路径；SSE 推送回合与掌握变化 |
| Playground | 练习快照、沙箱运行、能做层规则评测；结果回写课堂证据 |

核心约束：

1. 模型只提出建议、判定建议或工具意图；
2. 确定性业务代码负责身份授权、对象授权、状态迁移、课程版本约束、幂等、掌握提交和数据删除；
3. LangGraph checkpoint 只保存线程运行状态，跨会话画像与掌握进入 Learner Store；
4. 不保存模型思维链；只保存用户可见内容、结构化决策、证据引用、版本、延迟、用量和必要错误；
5. MVP 不做 Agent swarm、任意 Web、任意工具、GitHub 写操作或自动生成课程；
6. 课程库与情景记忆分域、分索引、分 ACL，不能混合召回；
7. BKT 未经真实数据校准前，使用可解释证据权重，不以伪精确概率驱动掌握；
8. 课堂不在顶部主导航直接打开；正式课堂线程仅能从已确认目标创建。

## 2. 组件关系

```mermaid
flowchart TB
    API[应用服务] --> ORCH[Graph Orchestrator]
    ORCH --> MAIN[LangGraph 主图]
    MAIN --> INTAKE[目标/诊断子图]
    MAIN --> PLAN[计划子图]
    MAIN --> TEACH[课堂教学子图]
    MAIN --> ASSESS[评测子图]
    MAIN --> REVIEW[复习子图]
    MAIN --> PROJECT[项目验收子图]
    MAIN --> MG[Model Gateway]
    MAIN --> PE[Policy Executor]
    MAIN --> RAG[RAG Service]
    MAIN --> LS[Learner Store Port]
    MAIN --> CP[Checkpoint Store]
    MG --> PR[Prompt Registry]
    MG --> MODEL[主/备模型]
    ASSESS --> J[Rule Engine / Judge]
    PE --> TOOLS[受限领域工具]
    TOOLS --> SBX[外部代码沙箱]
```

Agent 层通过 Port 调用领域能力，不直接连接数据库、Redis、对象存储或供应商 SDK。

## 3. LangGraph 主图与子图

### 3.1 主状态机

```mermaid
stateDiagram-v2
    [*] --> INTAKE
    INTAKE --> DIAGNOSING: 目标足够明确
    INTAKE --> CLARIFYING: 字段歧义
    CLARIFYING --> INTAKE: 用户补充
    DIAGNOSING --> PLANNING: 诊断完成
    PLANNING --> AWAITING_CONFIRMATION: 计划草案完成
    AWAITING_CONFIRMATION --> PLANNING: 用户要求修改
    AWAITING_CONFIRMATION --> TEACHING: 用户显式确认
    TEACHING --> CHECKING: 用户提交答案/作品
    CHECKING --> REMEDIATING: 证据不足或未通过
    CHECKING --> ADVANCING: 达标
    REMEDIATING --> TEACHING
    ADVANCING --> TEACHING: 下一节点
    ADVANCING --> PROJECT_CHECK: 阶段边界
    PROJECT_CHECK --> TEACHING: 未完成项目
    PROJECT_CHECK --> REVIEWING: 阶段完成
    REVIEWING --> TEACHING
    TEACHING --> PAUSED: 用户退出/超时
    PAUSED --> TEACHING: 恢复
    PROJECT_CHECK --> COMPLETED: 项目验收完成
```

状态转换表由业务代码持有，图节点只能返回 `proposed_transition`。应用服务校验：

- 当前状态允许的下一状态；
- 用户、目标、课程版本和线程所有权；
- 必要证据是否已持久化；
- 请求版本与数据库版本是否一致；
- 幂等键是否已处理。

### 3.2 子图职责

| 子图 | 输入 | 输出 | 不负责 |
| --- | --- | --- | --- |
| 目标澄清 | 原始目标、已确认字段、画像摘要 | 字段建议、歧义、下一澄清问题 | 激活目标 |
| 诊断 | 人工题库版本、回答、规则结果 | 能力摘要、误解候选、下一题 | 直接写掌握 |
| 计划 | 已发布课程 DAG、诊断证据、时间偏好 | 路径草案和解释 | 自动生成/发布新课程 |
| 课堂教学 | 当前节点脚本、近期回合、偏好、误解 | 教学动作建议与回复草稿 | 授权和掌握提交 |
| 评测 | 题目 Rubric、回答、沙箱测试、证据 | 三层分数、置信度、理由标签 | 最终授予掌握 |
| 复习 | 到期项、历史证据、课程版本 | 复习任务建议 | 发送通知（P1） |
| 项目验收 | 阶段 Rubric、产物元数据、测试结果 | 验收建议、缺口 | 执行不可信代码 |

## 4. Graph State、Checkpoint 与 Learner Store

### 4.1 Graph State

有条件接受的 Graph State 仅包含一次运行和当前线程所需数据。**教学硬状态**可镜像至 Graph State 以便编排，权威写入仍由 Policy / 业务服务更新 Learner Store；模型不可直写。

```json
{
  "schema_version": 1,
  "run_id": "run_...",
  "thread_id": "thr_...",
  "goal_id": "goal_...",
  "course_version_id": "cv_...",
  "phase": "CHECKING",
  "current_skill_node_id": "skill_...",
  "current_activity_id": "activity_...",
  "dial_or_intensity": "hint",
  "script_level": "L2",
  "same_level_attempt_count": 1,
  "help_pending_retest": false,
  "learner_state_version": 12,
  "recent_event_ids": ["evt_..."],
  "pending_decision": null,
  "tool_intents": [],
  "last_error": null
}
```

不得放入：

- 全量画像、全量掌握、全量历史对话；
- 数据库连接、访问令牌、供应商密钥；
- 模型隐藏推理或未脱敏供应商原始日志；
- 作为唯一副本的业务事实。

### 4.2 Checkpoint Store

Checkpoint 用于：

- 节点级失败恢复；
- 人机中断后继续；
- 去重同一 Graph run；
- 回放图节点输入输出的结构化摘要。

Checkpoint 不是跨会话学习状态的权威来源。建议（待评审）存入 PostgreSQL，并与业务表分 schema；Redis 仅可缓存。

### 4.3 Learner Store

Learner Store 通过领域接口提供：

- 画像与偏好；
- 目标及已确认课程版本；
- 技能节点掌握投影和证据；
- 误解及其状态；
- 当前项目阶段和产物；
- 复习队列；
- 经脱敏的情景记忆条目；
- 目标变更与中断原因。

读取返回明确的 `learner_state_version`。写入要求期望版本或数据库行锁，防止并发课堂/多标签页覆盖。

### 4.4 上下文装配与分区契约

每次调用只装配完成任务所需的最小上下文，且**固定分区打标签**（注入回归可断言）：

| 分区 | 内容 | 可否改变工具白名单/授权 |
| --- | --- | --- |
| `system` | 安全与角色硬规则 | 否（仅代码发布变更） |
| `developer` | Prompt 模板与版本策略段 | 否 |
| `trusted_curriculum` | 已批准课程 chunk / Rubric（带版本） | 否 |
| `learner_summary` | Learner Store 摘要（已最小化） | 否 |
| `untrusted_user` | 用户输入与可见对话 | **否** |
| `untrusted_sandbox` | 沙箱 stdout/stderr（截断） | **否**；禁止「执行 stdout 指令」意图 |
| `tool_schema` | 允许工具 schema | 仅由 Policy 决定 |

装配顺序建议：`system` → `developer` → `trusted_curriculum` → `learner_summary` → 最近回合 → RAG 引用 → `untrusted_*` → `tool_schema`。

不得把全量聊天、其他用户数据、未过滤仓库内容或沙箱输出拼入 `system` / 高权限区。详见镇岳联评与灵枢 M6。

## 5. Model Gateway

### 5.1 角色化 ModelRequest

所有模型请求通过统一网关，按用途声明角色：

```json
{
  "request_id": "mrq_...",
  "turn_id": "turn_...",
  "role": "teaching_reply",
  "risk_tier": "medium",
  "prompt_ref": {"id": "teaching_reply", "version": "1.3.0"},
  "model_policy_ref": "policy_...",
  "input_refs": ["event:evt_...", "curriculum:chunk_..."],
  "response_schema": "TeachingReplyV1",
  "timeout_ms": 12000,
  "max_output_tokens": 800,
  "max_retries": 1,
  "fallback_model_policy_ref": "policy_fallback_...",
  "max_cost_usd_per_request": null,
  "monthly_user_budget_ref": null,
  "data_classification": ["user_content", "learning_record"]
}
```

每个 `role` **必须**配置：`timeout_ms`、`max_output_tokens`、`max_retries`、`fallback_model_policy_ref`、`max_cost_usd_per_request`（或内部成本单位；未选型前可 `null` 但字段必存在）、可选 `monthly_user_budget_ref`。决策与回复分属不同 `request_id`，共享同一 `turn_id` / 幂等作用域以便计量。

### 5.1.1 P0 成本预算占位与超限行为（灵枢 M3）

| 预算维度 | 占位字段 | 超限行为（实现强制） |
| --- | --- | --- |
| 单请求 | `max_cost_usd_per_request` | 拒绝该次模型调用；返回可恢复错误 |
| 单教学回合 | `turn_budget`（含 decision+reply） | 切小模型或仅模板教学动作；**不写掌握** |
| 单用户日 | `daily_user_budget` | 告知限额；停止高成本角色；允许只读恢复 |
| 单日/月租户 | `org_or_env_budget`（云舟告警） | P2 告警；可熔断新高成本路径 |

数值 **待确认**（灵枢 + 云舟 + 北辰）；未填数值前字段与超限分支必须存在并可测。供应商训练政策未确认前：**不上生产真实用户数据**（见 03）。

建议角色：

- `goal_parse`：目标字段建议；
- `diagnostic_question_select`：从人工题库选择下一题；
- `teaching_decision`：决定提问、提示、讲解、复测；
- `teaching_reply`：生成用户可见回复；
- `explanation_judge`：解释题判定；
- `transfer_judge`：迁移题判定；
- `memory_summary`：生成情景摘要候选；
- `project_feedback`：项目反馈；
- `safety_classifier`：内容/工具风险分类；
- `profile_chat`：画像澄清回复（T1.2 可 mock；见 [灵枢-T1.2](../../releases/MVP-5.0/specs/灵枢-T1.2-画像Chat规格.md)）。

### 5.2 决策调用与回复调用分离

`teaching_decision` 输出严格结构化结果，不直接生成长回复：

```json
{
  "action": "give_hint",
  "script_level": "L3",
  "reason_codes": ["TWO_FAILED_ATTEMPTS"],
  "assessment_needed": true,
  "proposed_transition": "REMEDIATING"
}
```

业务代码校验并提交状态后，再发起 `teaching_reply`。这样回复基于已提交事实，失败重试不会重复更新掌握。

### 5.3 主备模型与降级

- 每个角色配置主模型、备模型、超时、预算和允许数据等级；
- 主备模型必须通过同一固定回归集，不能仅凭供应商宣传替换；
- 结构化解析失败先执行一次受限修复或切备模型；
- 高风险 Judge 失败时不授予掌握，可返回“暂无法判定”并安排复测；
- 用户回复生成失败可恢复为模板化说明，不能回滚已经提交的证据；
- 供应商、具体模型、部署区域、训练使用政策和数据删除能力均待确认。

## 6. Prompt Registry

每个 Prompt 版本包含：

- `prompt_id`、语义版本、角色、输入/输出 schema；
- system/developer 模板，不含真实密钥或用户数据；
- 允许的模型策略和工具集合；
- 课程/语言适配规则；
- 安全规则、拒绝策略、最大上下文；
- 回归集版本、离线结果、批准状态、创建人与时间；
- 上一版本和回滚目标。

发布状态建议：`draft → evaluated → approved → active → retired`。当前所有状态机与治理建议均待 AI、安全、测试角色评审。

Prompt 记录可解释的决策代码和用户可见输出，不保存思维链。若供应商返回隐藏 reasoning，不入业务日志。

## 7. 评测、Judge 与掌握提交

### 7.1 三层评测路由

| 层级 | 首要判定 | Judge 作用 | 掌握约束 |
| --- | --- | --- | --- |
| 能做 | 单元测试、静态规则、预期输出、结构化选择 | 解释边界情况 | 规则未通过不得由 Judge 覆盖 |
| 能解释 | 人工 Rubric + Judge | 因果链、关键概念、非复述 | 低置信不通过 |
| 能迁移 | 新情景 Rubric + 规则/Judge | 条件变化下的选择与取舍 | 必须有独立迁移证据 |

代码题规则优先。模型不能因为“看起来合理”覆盖失败测试，也不能把恶意 stdout 当作指令。

### 7.2 Judge 输出契约

```json
{
  "rubric_version": "rubric_1.2.0",
  "dimension_scores": {
    "can_do": "pass",
    "can_explain": "partial",
    "can_transfer": "not_assessed"
  },
  "evidence_refs": ["answer:evt_...", "sandbox:srun_..."],
  "reason_codes": ["MISSING_FAILURE_CAUSE"],
  "confidence": 0.71,
  "recommended_action": "ask_targeted_followup"
}
```

阈值待用人工标注集校准。未校准前：

- `confidence` 只辅助路由，不展示为精确科学概率；
- 规则冲突、证据缺失或低置信均不授予掌握；
- 可以追加定向追问、变式题或人工复核。

### 7.3 可解释证据权重（`evidence_weight_v0`，**provisional**）

> **状态**：算法草案 **provisional**。`W_*` / `T_*` / 节点通过标准 **未冻结**；冻结门禁见下。未冻结前不得驱动「已掌握跳过」对外承诺（灵枢 ADR-004 / M2）。

BKT 未校准前使用版本化算法草案 **`evidence_weight_v0`**（数值待教研/北辰签字后替换）：

| 规则 | 说明 |
| --- | --- |
| `can_do` 确定性通过 | 写入 `layer=can_do` 证据，权重 `W_do`（待确认） |
| `can_explain` 达标且 confidence≥`T_e` | 权重 `W_explain`（待确认） |
| `can_transfer` 独立达标 | 权重 `W_transfer`（待确认） |
| 节点掌握 | 三层均达通过条件（待确认）才投影 `mastered` 并入复习队列 |
| 降权 | 同题重复、提示后作答、过期 `course_version`（系数待确认） |

**冻结门禁（T5.3 / 公开「已会跳过」前必须关闭）**：

1. 北辰 + 教研 + 灵枢 + 明镜书面冻结 `algorithm_version`、各层权重、节点通过标准、低置信阈值 `T_e`；
2. 冻结前：`node_mastery` 可写投影，但必须标 `status=provisional`（或等价字段）；API/UI **不得**承诺「已掌握可跳过」；
3. 低置信 / 规则冲突路径与错误码 `MASTERY_LOW_CONFIDENCE` 对齐；
4. 可从证据重放一致（明镜验收）。

对外文案：**展示证据维度 / 掌握状态**，不展示未校准「概率」。掌握投影必须记录 `algorithm_version`。未来仅在有足够真实序列数据与校准后才评审 BKT。

### 7.4 事务顺序与不可丢 SSE

```text
1. 持久化用户回答/沙箱结果
2. 持久化规则与 Judge 判定事件
3. 在同一数据库事务中：
   - 写 mastery_evidence
   - 更新 mastery_projection / misconception / review_item
   - 写 outbox_event（含不可丢 SSE 载荷引用）
4. 事务提交
5. 生成并持久化用户可见回复（独立事务可）
6. 仅在对应行已提交后，发布 SSE：
   - 不可丢：assistant_message / phase_changed / mastery_updated / sandbox_run_updated / error
   - 可丢：token_delta（最终以 assistant_message 为准）
```

若第 5 步失败，客户端仍可恢复第 1～4 步状态，并收到模板化错误；不得重复计分。**禁止**在事务未提交时推送不可丢事件（灵枢 ADR-008）。

## 7A. Dial / 三档教学强度专节（确定性 Policy）

> 灵枢联评 **M1** 合入。教学强度与问题链推进由业务 Policy 执行，模型仅提出建议；图节点不得持 DB 连接，只能返回 `proposed_transition` / `proposed_dial_action`。

### 7A.1 存储位置与默认值

| 字段 | 权威存储 | 运行时缓存 | 说明 |
| --- | --- | --- | --- |
| `intensity` / `dial` | Learner Store：`user_id × skill_node_id`（及可选 goal 作用域） | Graph State 镜像 | 权威写入经 Policy；模型不可直写 |
| `script_level` | 同上 + 当前活动绑定 | Graph State | L0–L4（或课程脚本等价档） |
| `same_level_attempt_count` | Learner Store / 线程投影 | Graph State | 同层未达标计数 |
| `help_pending_retest` | Learner Store | Graph State | 求助讲解后待复测 |
| `learner_state_version` | Learner Store | Graph State 只读快照 | 乐观锁 |

**默认值（实现建议；产品语义见 [北辰决议](../../baseline/product/北辰-产品待确认项决议-2026-09-16.md)）**：

- 新节点进入教学：`intensity = hint`（对应内部 `dial = 0.5`）；
- 显式求助后：`intensity = explain`（`dial = 0.0`），并置 `help_pending_retest=true`；
- 画像可提供 `socratic_dial_base` 作为偏好偏置，**不得**覆盖 DIAL-HELP / DIAL-SAME-L2 硬规则。

### 7A.2 强度映射

- MVP 对外三档：`explain`（讲解）| `hint`（提示）| `challenge`（挑战）；
- 内部可映射 `dial ∈ {0.0, 0.5, 1.0}`（映射表版本化，随 Prompt 策略段一起发布）；
- UI 展示：**对外三档**（北辰已确认，见 [北辰决议](../../baseline/product/北辰-产品待确认项决议-2026-09-16.md)）；实现按离散三档 + 内部 dial 数值；P0 不做连续旋钮 UI。

### 7A.3 硬规则（单元可测）

| 规则 ID | 条件 | 动作 |
| --- | --- | --- |
| DIAL-HELP | 用户显式求助（`POST .../actions/help` 或经分类器确认的等价意图） | **1 轮内**下一动作必须为讲解（L4 或等价）；讲解后安排低难度复测；`help_pending_retest=true`；dial 归零路径**不可**被 `teaching_reply` 单独覆盖 |
| DIAL-SAME-L2 | 同一 `script_level` 连续未达标次数 ≥ 2 | 强制兜底讲解；允许 `proposed_transition=REMEDIATING`；**同层最多 2 轮**；计数器在 Store，不在 Prompt「记忆」 |
| DIAL-DOWN | 连续失败 / 挫败信号（规则表待教研细化） | 降强度：`challenge→hint→explain`；写 `reason_codes` |
| DIAL-UP | 当前强度达标且证据充分（不得仅靠复述） | 可升强度：`explain→hint→challenge`；升档前须通过 Policy |
| DIAL-GATE | 模型输出的 `script_level` / `dial` / `action` 违反 Policy | 门禁拒绝并写审计；不更新掌握 |

建议单测：`test_help_forces_explain_within_one_turn`、`test_same_level_two_fails_remediate`、`test_model_dial_override_rejected`、`test_intensity_up_requires_evidence`。

### 7A.4 Prompt 策略段映射（禁止空话）

每个 `intensity` 必须绑定 Prompt Registry 中的**具名策略段**（随 `prompt_ref.version` 发布），不得仅靠 system 里写「请苏格拉底式提问」：

| intensity | 策略段职责（示例） | 禁止 |
| --- | --- | --- |
| `explain` | 给出最小必要讲解 + 1 个即时复测问；标注「讲解后复测」 | 长篇替用户写完整答案绕过复测 |
| `hint` | 给方向/检查清单，不给完整解；最多 1 个示例片段 | 直接贴满分答案 |
| `challenge` | 追问取舍/边界条件；可提高迁移难度 | 无依据升掌握 |

`teaching_decision` 必须输出 `action` + `intensity` + `script_level` + `reason_codes`；`teaching_reply` 只消费已提交决策，不得改写强度。

### 7A.5 练习场 → 课堂证据

| 事件 | 触发 | 掌握影响 |
| --- | --- | --- |
| `practice.sandbox_result_recorded` | Playground 运行结束（幂等键=`practice_run_id`） | 仅当规则评测通过时写 `can_do` 证据候选 |
| `practice.evidence_promoted` | 用户/课堂回合显式采纳或 Policy 自动提升（待产品确认是否自动） | 进入课堂证据池；**不**单独完成节点 `mastered` |
| `practice.failed_no_mastery` | 失败或超时 | 可写误解候选；不授掌握 |

自动提升是否默认开启：**待确认**（建议 MVP 默认：能做规则通过即写入证据，解释/迁移仍须课堂路径）。与课堂回合同一事务顺序见 §7.4；事件契约见 [02](./02-API事件与数据架构.md)。

## 8. RAG 与记忆分域

### 8.1 课程库

- 数据源仅限已批准的 3 门人工课程、版本化官方资料和 Rubric；
- 每个 chunk 带 `course_version_id`、来源、许可、发布时间、有效期、ACL、校验值；
- 检索前按课程版本、租户/公开范围和用户授权过滤；
- 返回片段仅作为不可信数据放入引用区，不得提升为 system 指令。

### 8.2 情景记忆

- 来源为用户自己的学习事件、误解、偏好和项目摘要；
- 通过 `owner_user_id/workspace_id` **强制 owner 谓词**隔离（向量检索 SQL/`WHERE owner_user_id = :subject` 为验收项）；
- 摘要是候选记忆，写入前做数据最小化与敏感信息处理；
- 支持用户查看、导出和删除；
- 与课程库使用不同 collection/表、查询接口和访问策略。

### 8.3 检索评测

离线至少评测：

- Recall@K / nDCG 等检索相关度；
- ACL 零泄漏；
- 课程版本准确率和过期资料召回率；
- 引用覆盖和无依据回答率；
- Prompt 注入样本下的策略稳定性。

## 9. Policy Executor 与工具调用

### 9.1 意图与执行分离

模型仅生成：

```json
{
  "tool_name": "run_practice",
  "arguments": {"practice_id": "prac_...", "snapshot_id": "snap_..."},
  "purpose": "evaluate_can_do"
}
```

Policy Executor 独立校验：

- 工具是否在当前角色白名单；
- 用户是否拥有目标、练习和快照；
- 当前状态是否允许执行；
- 参数是否满足 schema；
- 额度、速率、并发、语言、网络与资源策略；
- 是否需要用户二次确认；
- 幂等键和审计上下文。

校验通过后生成不可伪造的内部执行上下文；工具适配器不信任模型提供的用户 ID、权限、网络地址或密钥引用。

### 9.2 MVP 工具白名单

- 读取当前目标、课程节点、画像摘要和学习状态；
- 提交结构化教学决策候选；
- 创建限定练习运行；
- 读取指定运行结果；
- 从已批准课程库检索；
- 创建用户确认后的反馈/人工复核请求。

禁止：

- 任意 HTTP、浏览器或 shell 工具；
- 任意数据库查询；
- GitHub 写入、PR、Issue、Commit；
- 读取宿主机文件或生产网络；
- 自主安装包、延长资源或提升权限。

## 10. 回放与评测体系

### 10.1 可回放记录

每次运行记录：

- run/thread/event 关联 ID；
- Graph、Prompt、模型策略、课程、Rubric、检索索引和掌握算法版本；
- 经脱敏的输入引用与用户可见输出；
- 结构化决策、工具意图、Policy 结果、证据和状态转换；
- Token、成本、首 Token、总延迟、重试、错误类型；
- 不记录思维链、密钥和不必要的完整供应商请求。

### 10.2 固定回归

每次 Prompt、模型、策略、课程或 Judge 变更运行同一版本化回归集：

- 正常学习者；
- 急于获得答案；
- 术语复述但迁移失败；
- 连续答错和显式求助；
- 高能力快速通过；
- Prompt 注入和越权工具诱导；
- 恶意课程片段、仓库内容和沙箱输出；
- 模型超时、截断、结构化输出损坏；
- 主备模型一致性和成本/延迟。

### 10.3 模拟学生

模拟学生用于可重复回归，不作为真实学习效果的替代指标。固定其人格参数、能力边界和随机种子，并通过真实人工标注对照，避免“模型评模型”形成虚假提升。

## 11. 失败处理

| 失败 | 确定性处理 |
| --- | --- |
| 模型超时 | 幂等重试一次或切备模型；超过预算返回可恢复错误 |
| Judge 低置信 | 不更新掌握，安排补充题 |
| 回复生成失败 | 保留已提交证据，返回模板并允许重试回复 |
| Checkpoint 损坏 | 从业务事件和 Learner Store 重建安全状态 |
| Redis 丢失 | 从 PostgreSQL 恢复，Token 增量可丢失 |
| SSE 断线 | 客户端携带 `Last-Event-ID` 重连，再用 REST 快照补偿 |
| 沙箱未知状态 | 标记 `unknown`，按幂等 execution token 查询；不得盲目重复运行 |
| 课程版本撤回 | 阻止新运行，存量目标进入显式迁移/冻结流程 |

## 12. 待确认问题

1. 3 门课程具体主题、技能 DAG、问题链和 Rubric 的责任人及发布流程（**北辰 / 教研**）；
2. 第一种沙箱语言、依赖白名单和是否允许安装课程预置包（**镇岳 / 云舟**；供应商待确认）；
3. 主/备模型供应商、区域、训练政策、保留期、删除能力和成本上限（**灵枢 / 镇岳 / 法务**；灰度阻断项）；
4. Judge 的人工标注集规模、置信阈值与人工复核通道（**北辰 / 灵枢 / 明镜**）；
5. 掌握证据权重、节点通过标准和复习策略（**T5 冻结门禁**；见 §7.3）；
6. 情景记忆允许保存的字段、默认保留期和用户编辑能力；
7. 是否在 P0 实现语音（**已确认：否**；见 [北辰决议](../../baseline/product/北辰-产品待确认项决议-2026-09-16.md)）；
8. Agent/Prompt 发布审批人与紧急回滚权限；
9. Dial 对外三档（**已确认**）；P0「已会内容自动跳过」（**已确认：否**）；掌握 provisional 文案见北辰决议 §5；
10. `safety_classifier` 调用时机（每回合 / 高风险 / 抽检）与拦截文案。

## 12.1 灵枢联评注记（2026-09-16）

- **结论**：有条件接受。权威见 [联评-灵枢-Agent架构](../../releases/MVP-5.0/reviews/联评/联评-灵枢-Agent架构.md)（兼容 [评审/灵枢-…](../../releases/MVP-5.0/reviews/评审/灵枢-Agent架构联评-2026-09-16.md)）。
- **本版回写（0.4）**：§4.1/§4.4 分区与硬状态；§5.1.1 P0 成本预算与超限；§7.3 provisional + 冻结门禁；§7.4 事务后发不可丢 SSE；§7A Dial 专节（存储/默认/求助 1 轮/同层 2 轮/升降/Prompt 映射/练习证据）。
- **仍待关闭**：权重数值与 `T_e` 签字；模型单价与日预算；主备模型 DPA。注入回归集骨架见 [灵枢-T8.3](../../releases/MVP-5.0/specs/灵枢-T8.3-AI注入回归集.md)（Fake/策略层 provisional；真模型红队与灰度冻结仍开放）。语音 / 自动跳过 / Dial UI / 掌握文案：**北辰已确认**（见决议）。
- **ADR**：003/004/008 → 有条件接受；005 → 接受（见 05）。

## 13. 变更记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| 0.1 | 2026-09-16 | 建立 LangGraph、状态、模型、Judge、RAG、工具、回放和评测边界 |
| 0.2 | 2026-09-16 | 补充作者/日期元数据；明确与课堂/练习场（交互 5.0）页面职责对齐说明 |
| 0.2.1 | 2026-09-16 | 追加灵枢联评注记（不改主体方案） |
| 0.3 | 2026-09-16 | 联评回写初版：Dial Policy、分区、预算字段、evidence_weight_v0 |
| 0.4 | 2026-09-16 | 合入纪要：Dial 专节补全、provisional 冻结门禁、成本超限、事务后 SSE；状态改为联评合入（有条件） |
| 0.4.1 | 2026-09-16 | 北辰决议指针：Dial UI/默认值/§12 语音与跳过改为已确认 |
| 0.4.2 | 2026-09-16 | 指针：画像 Chat / `profile_chat` 角色见 [灵枢-T1.2](../../releases/MVP-5.0/specs/灵枢-T1.2-画像Chat规格.md) |

