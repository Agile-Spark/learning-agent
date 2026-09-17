# 灵枢 · MVP-5.1 真实 LLM 接入与 Mock 退役规格

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.1.0 |
| 文档状态 | `in_review`（供穹顶任务拆分 / 镇岳安全并行 / 北辰准入） |
| 作者 | 灵枢（AI 应用工程师） |
| 日期 | 2026-09-17 |
| 输入 | [北辰-MVP-5.1 需求](../product/北辰-MVP-5.1-系统可运行与去Mock需求.md)（Q1/Q7/Q9）；[01-Agent与学习状态架构](../../../baseline/architecture/01-Agent与学习状态架构.md) §5–§7 / §10；现状 `ModelGateway` / `FakeModelGateway` / `ProfileService` / `ClassroomGraphOrchestrator` / Judge |
| 非目标 | Judge 本批强制切真；真沙箱；staging/prod 托管验收；CI 全链路真实 LLM；主备模型 DPA 定稿 |

---

## 0. 决议对齐（不可再拍）

| ID | 结论 | 本规格落实 |
| --- | --- | --- |
| Q1 | 完整运行 = 本地 + Compose；**CI 可用 Fake** | `MODEL_GATEWAY_MODE=fake` 仅测试/CI；本地默认 `live` |
| Q7 | **画像 Chat + 课堂教学决策/回复** 必真；**Judge 不强制同批** | §2 退役清单；§1 调用路径 |
| Q9 | 沙箱保持 mock | 不纳入 LLM 切真验收 |

**产品底线（需求 §4.8 / §6.1）**：配置真实 LLM env 后，画像 Chat 与课堂回合**不得**返回 Fake 固定稿；未配置时**失败可诊断**，禁止静默 Fake 成功。

---

## 1. 真实 LLM 接入规格

### 1.1 设计原则

1. **统一 Port**：继续经 `ports.model_gateway.ModelGateway.complete(ModelRequest) → ModelResponse`；禁止应用层 / LangGraph 节点直连供应商 SDK。
2. **配置只进 env**：密钥、Base URL、模型名、超时、模式开关仅环境变量；仓库只维护 `.env.example` 占位（无真实密钥）。
3. **角色化请求**：`role` ∈ `profile_chat` | `teaching_decision` | `teaching_reply`（本版必真）；`judge` / 其余角色本版可继续 Fake / 启发式。
4. **决策与回复分离**（01 §5.2）：课堂仍 `decide` → Policy 提交 → `reply`；各有独立 `request_id`，共享 `turn_id`。
5. **不落思维链**：只持久化用户可见文案、结构化决策、`prompt_ref`、用量、延迟、错误码；禁止完整 Prompt / 供应商原文入业务日志。

### 1.2 Env 配置项（权威清单）

写入 `.env.example` 与 Settings；云舟对齐 Compose / README。

| Env | 类型 | 本地默认（建议） | CI/测试默认 | 说明 |
| --- | --- | --- | --- | --- |
| `MODEL_GATEWAY_MODE` | `live` \| `fake` \| `recorded` | **`live`** | **`fake`** | **唯一**允许 Fake 的运行时开关；`live` 下禁止回退 Fake |
| `MODEL_PROVIDER` | string | `openai_compatible` | （fake 时忽略） | 首版仅 `openai_compatible`（OpenAI Chat Completions 兼容） |
| `MODEL_BASE_URL` | URL | 必填（live） | — | 如 `https://api.openai.com/v1` 或兼容网关 |
| `MODEL_API_KEY` | secret | 必填（live） | — | 不得提交；空 / 占位 `replace-me*` → 配置失败 |
| `MODEL_NAME` | string | 必填（live） | — | 默认聊天模型（decision/reply/profile 共用，可被 role override） |
| `MODEL_NAME_PROFILE_CHAT` | string \| 空 | 空→`MODEL_NAME` | — | 可选：画像专用模型 |
| `MODEL_NAME_TEACHING_DECISION` | string \| 空 | 空→`MODEL_NAME` | — | 可选：决策（宜小/快/结构化） |
| `MODEL_NAME_TEACHING_REPLY` | string \| 空 | 空→`MODEL_NAME` | — | 可选：回复（可稍大） |
| `MODEL_TIMEOUT_MS` | int | `30000` | — | 单次 complete 硬超时（默认） |
| `MODEL_TIMEOUT_MS_PROFILE_CHAT` | int \| 空 | 空→上表 | — | 画像超时覆盖 |
| `MODEL_TIMEOUT_MS_TEACHING_DECISION` | int \| 空 | `20000` 建议 | — | 决策超时 |
| `MODEL_TIMEOUT_MS_TEACHING_REPLY` | int \| 空 | `30000` 建议 | — | 回复超时 |
| `MODEL_MAX_OUTPUT_TOKENS` | int | `1024` | — | 默认上限；按 role 可再收紧 |
| `MODEL_MAX_RETRIES` | int | `1` | `0`（fake） | 仅幂等/瞬时网络；**429/超时不无限重试** |
| `MODEL_FALLBACK_NAME` | string \| 空 | 空=无备模型 | — | 可选备模型；须同 Provider；未配则结构化失败直接报错 |
| `MODEL_DAILY_USER_BUDGET_USD` | float \| 空 | `null`（本版可空） | — | 01 §5.1.1 占位；有值则超限可拒 |
| `MODEL_MAX_COST_USD_PER_REQUEST` | float \| 空 | `null` | — | 单请求成本上限占位 |
| `MODEL_LOG_PROMPT_PREVIEW` | bool | `false` | `false` | **禁止**在非本地调试为 true；即便 true 也只截断哈希级预览，不含密钥 |

**启动校验（live）**：

| 条件 | 行为 |
| --- | --- |
| `MODEL_GATEWAY_MODE=live` 且缺 `MODEL_API_KEY` / `MODEL_BASE_URL` / `MODEL_NAME` | **进程可启动**，但画像 Chat / 课堂 turn 调用时返回配置错误（见 §3）；**不得**静默切 Fake |
| `MODEL_GATEWAY_MODE=fake` 且 `APP_ENV∈{production,prod}` | **拒绝启动**（与 `AUTH_DEV_LOGIN` 同级硬门禁） |
| `MODEL_GATEWAY_MODE` 未设 | 本地/`APP_ENV=local|development` → 默认 `live`；`APP_ENV=test` → 默认 `fake`；CI 显式设 `fake` |

> **待确认（非阻断）**：是否在 `live` 缺 key 时 **启动即失败** vs **懒失败**。灵枢推荐 **懒失败**（便于只跑 Auth/DB 的开发者），但 README 必须写清「画像/课堂主路径需配齐 LLM env」。

### 1.3 Provider 抽象

```text
Settings / factory
        │
        ▼
┌───────────────────┐
│  ModelGatewayPort │  complete(ModelRequest) → ModelResponse
└─────────┬─────────┘
          │
    ┌─────┴──────┬─────────────────┬──────────────────┐
    ▼            ▼                 ▼                  ▼
FakeModel   RecordedModel   OpenAICompatible     (未来) 其他 Provider
Gateway     Gateway         Adapter
(CI/单测)   (契约回放)      (本版 live)
```

| 适配器 | 路径（建议） | 用途 |
| --- | --- | --- |
| `FakeModelGateway` | 现有 `adapters/llm/fake_model.py` | CI / 单测 / `MODE=fake` |
| `RecordedModelGateway` | 现有 `recorded_model.py` | 契约回放（可选保留） |
| `OpenAICompatibleModelGateway` | **新增** `adapters/llm/openai_compatible.py` | live：HTTP Chat Completions（或等价），JSON mode / tool-less structured parse |
| `get_model_gateway()` | **新增** `adapters/llm/factory.py` | 按 `MODEL_GATEWAY_MODE` 装配；供 Profile / Orchestrator 注入 |

**OpenAICompatible 最小行为**：

1. 将 `ModelRequest` 装配为 messages：`system`/`developer`（Prompt Registry 模板）+ 分区上下文（01 §4.4）；`untrusted_*` 不得升权。
2. `teaching_decision` / Judge 类：要求 **structured JSON**（`response_format` 或严格解析）；解析失败 → 一次受限修复或切 `MODEL_FALLBACK_NAME`；仍失败 → `UPSTREAM_MODEL_ERROR`。
3. `teaching_reply` / `profile_chat`：输出 JSON 含 `assistant_message`（或约定纯文本再包装）；须尊重已提交 `committed_decision`（Dial 硬规则，现有 `assert_reply_respects_committed`）。
4. 映射用量到 `TokenUsage`；`raw_model_ref` 仅存模型名 / 请求 id 短引用，不存全文。
5. HTTP：硬超时 = `timeout_ms`；连接错误 / 5xx → 可按 `max_retries` 重试；**429** → 映射限流错误，默认不重试或最多 1 次短退避。

**Prompt / policy 版本（本版最小）**：

| role | `prompt_ref`（建议首版） | `model_policy_ref`（live） | 备注 |
| --- | --- | --- | --- |
| `profile_chat` | `profile_chat@0.2.0` | `profile_chat_v0_live` | 取代 `profile_chat_v0_mock` |
| `teaching_decision` | `teaching_decision@0.2.0` | `teaching_decision_v0_live` | 取代 `*_v0_fake` 默认 |
| `teaching_reply` | `teaching_reply@0.2.0` | `teaching_reply_v0_live` | 同上 |
| `judge` | （沿用） | `judge_v0_fake` / 启发式 | **本版不强制 live** |

Prompt 正文可先以内嵌常量 / 小型 registry 落地；须带语义版本，变更可回退。禁止把密钥或用户全量历史写入模板。

### 1.4 画像 Chat 调用路径

**现状**：`ProfileService.append_chat_turn` 内联 `[mock] Got it…` 模板，**未**经 `ModelGateway`；`model_policy_ref=profile_chat_v0_mock`。

**目标路径**：

```text
POST /api/v1/me/profile/chat/turns
  → ProfileService.append_chat_turn
      → ROLE_REQUIRED 门禁（保留）
      → 装配 ModelRequest(
            role="profile_chat",
            prompt_ref=profile_chat@0.2.0,
            model_policy_ref=profile_chat_v0_live | …_fake,
            context={ learner_summary, untrusted_user.message, recent_turns_truncated }
         )
      → ModelGateway.complete  （事务外）
      → 解析 assistant_message
      → 写 ProfileStore（chat_turns / 可选字段合并）
  → 响应含 model.model_policy_ref、usage（非 Fake 固定稿）
```

| 项 | 要求 |
| --- | --- |
| regenerate | 本版：**可继续占位**（非 Q7 强制面）；若走模型须同 Gateway；文档标注 |
| 字段合并 | 启发式 keyword merge **可保留为辅助**；权威摘要以模型回复 + 显式结构化字段为准（后续可加 schema） |
| 验收 | 响应 `assistant_message` **不得**以 `[mock]` 前缀或固定英文模板为成功标准；`model_policy_ref` 在 live 下为 `*_live` |
| Fake 模式 | `MODE=fake` 时 Fake 适配器须实现 `role=profile_chat`（扩展现有 Fake），供 CI |

### 1.5 课堂（教学决策 / 回复）调用路径

**现状**：`ClassroomGraphOrchestrator` 默认 `FakeModelGateway()`；API 文案写明 Fake；policy `teaching_*_v0_fake`。

**目标路径**：

```text
POST /api/v1/classroom/threads/{id}/turns
  → ClassroomService
      → orchestrator.decide  → ModelGateway(teaching_decision)  // 事务外
      → Dial / can_do Policy（确定性）
      → 持久化用户回答 / 决策事件 / 可选 Judge（启发式或 Fake）
      → orchestrator.reply → ModelGateway(teaching_reply)       // 事务外
      → 持久化 assistant_message → SSE
```

| 项 | 要求 |
| --- | --- |
| 默认 Gateway | `get_graph_orchestrator()` / `get_model_gateway()` 按 Settings 装配；**禁止**硬编码 `FakeModelGateway()` 为本地默认 |
| prompt_ref | 去掉硬编码 `teaching_*_v0_fake` id；随 policy 版本 |
| API summary | 去掉「Fake model」对外表述；改为「Model Gateway（live/fake 由 env）」 |
| Dial / 能做优先 | 不变；模型不可覆盖规则失败 |
| Judge | 继续 `evaluate_judge` 启发式 / Fake；**不**挡课堂回合切真 |
| 验收 | live 下回合文案非常量 Fake 稿；失败见 §3 |

### 1.6 工厂与依赖注入（实现约束）

```python
# 伪代码 — 供穹顶 / 玄武任务引用
def get_model_gateway() -> ModelGateway:
    mode = settings.model_gateway_mode
    if mode == "fake":
        return FakeModelGateway()
    if mode == "recorded":
        return RecordedModelGateway(...)
    if mode == "live":
        return OpenAICompatibleModelGateway(settings=...)
    raise ConfigError(...)
```

- 单测：`reset_*_for_tests` 注入 Fake / Recorded。
- CI：`APP_ENV=test` + `MODEL_GATEWAY_MODE=fake`（或 pytest fixture 强制 Fake）。
- **禁止**：`live` 配置缺失时 `or FakeModelGateway()`。

---

## 2. Mock 退役清单

### 2.1 必须切真（本地默认 live）

| 模块 | 现状 | 退役动作 | 验收信号 |
| --- | --- | --- | --- |
| 画像 Chat | 内联 `[mock]` 字符串 | 经 ModelGateway live；废默认 `profile_chat_v0_mock` | 无 `[mock]` 成功路径；policy=`*_live` |
| 课堂 `teaching_decision` | FakeModelGateway | live Adapter + policy `*_live` | 结构化决策非仅 `FAKE_OPENING` |
| 课堂 `teaching_reply` | Fake 拼 L0 占位句 | live Adapter | 回复随用户输入/脚本变化，非固定占位 |
| Orchestrator 默认 | `model or FakeModelGateway()` | factory 按 env | 本地未设 fake 时走 live |
| OpenAPI/API 文案 | 「Fake model」 | 改为 Gateway 模式描述 | 契约/文档诚实 |

### 2.2 本版可保留（Fake / fixture / mock）

| 模块 | 理由 | 约束 |
| --- | --- | --- |
| `FakeModelGateway` / `RecordedModelGateway` | CI、单测、注入回归（T8.3） | 仅 `MODE=fake|recorded` 或测试注入 |
| Judge（启发式 / Fake / 注入） | Q7 不强制同批 | 文档标注「非真 LLM Judge」；掌握仍 provisional |
| 诊断 `diagnostic_bank_v0_mock` | 内容冻结题库 ≠ LLM mock | 保留 |
| 课纲 `course_catalog_v0_mock` / YAML 包 | 同上 | 保留 |
| 沙箱 `SANDBOX_BACKEND=mock` | Q9 | 保留；不得宣称真隔离 |
| 项目验收 `use_fake_judge` | 非本轮主路径 | 可保留；文档诚实 |
| 画像 regenerate 占位 | 非 Q7 强制 | 可留；建议标注 mock |
| ai_eval `runner` + Fake | CI 无外网 | **必须**继续 Fake |

### 2.3 明确不做 / 延后

| 项 | 说明 |
| --- | --- |
| Judge 强制 live | P1 可选跟进；需独立评测集与成本预算 |
| 诊断题选择 / 计划生成 LLM | 当前规则引擎；本版不扩 |
| 真沙箱 E2B 默认 | Q9 |
| 生产 DPA / 训练政策定稿 | 灰度阻断，非 5.1 |

### 2.4 Judge 跟进建议（非本批阻断）

1. 保持启发式 + Fake 门禁，保证能解释/能迁移路径可测。
2. 后续 `MODE` 可增 `judge_live` 独立开关，避免与课堂强绑。
3. 切真前：固定 Rubric 回归集、低置信不授掌握、成本单列。

---

## 3. 失败行为（产品可感知）

对齐需求：稳定 `error.code` + 前端 i18n；**禁止假绿**。

### 3.1 错误码映射

| 场景 | HTTP | `error.code` | `details` 建议 | 用户可见（zh 语义，前端映射） |
| --- | --- | --- | --- | --- |
| live 未配置 key/base_url/model | **503** | **`MODEL_CONFIG_MISSING`**（**新增**） | `missing_fields[]`, `gateway_mode` | 「AI 服务未配置，请联系管理员或检查本地环境变量」 |
| 供应商超时 | **504** | `UPSTREAM_TIMEOUT`（已有） | `role`, `timeout_ms` | 「AI 响应超时，请稍后重试」 |
| 供应商 5xx / 解析彻底失败 | **502** | `UPSTREAM_MODEL_ERROR`（已有） | `role`, `provider_status?`（无密钥） | 「AI 服务暂时不可用」 |
| 供应商 429 / 本端限流 | **429** | `RATE_LIMITED`（已有） | `scope=model|user`, `retry_after_sec?` | 「请求过于频繁，请稍后再试」 |
| 单请求/日预算超限 | **429** 或 **402**（若已有计费码则对齐） | **`MODEL_BUDGET_EXCEEDED`**（**新增**，有预算配置时） | `budget_ref`, `role` | 「今日 AI 额度已用完」 |
| 结构化决策校验失败（业务） | **422** | `STATE_TRANSITION_DENIED` 或既有 Dial/阶段码 | 既有 | 沿用课堂状态文案 |
| Fake 模式误用于 prod | 启动失败 | （进程） | — | 运维可见 |

> **新增码**须进 OpenAPI `ErrorCode` enum + 前端 zh/en 映射（织梦 / 明镜）。若穹顶希望收敛码表，可用 `UPSTREAM_MODEL_ERROR` + `details.reason=config_missing`，但产品验收更偏好独立 `MODEL_CONFIG_MISSING`（灵枢推荐独立码）。

### 3.2 行为细则

| 规则 | 说明 |
| --- | --- |
| 静默 Fake | **禁止**：`live` 缺配置或上游失败时不得改写为 Fake 成功响应 |
| 已提交证据 | 决策已落库、回复失败：返回可恢复错误 + 模板化「回复生成失败，状态已保存」；**不回滚**已提交证据（01 §5.3） |
| SSE | 失败发不可丢 `error` 事件；`token_delta` 可无 |
| 日志 | 记 `request_id`, `user_id`, `role`, `latency_ms`, `error_code`, `model_name`；禁止 API key、Cookie、完整 Prompt、思维链 |
| 画像 vs 课堂 | 同一套码；`details.surface=profile_chat|classroom` |

### 3.3 验收用例（产品可测）

1. 清空 `MODEL_API_KEY`，`MODE=live`：画像 turn / 课堂 turn → 明确配置错误（非 200 + mock 稿）。
2. 配齐 key：两路径 200，文案非常量 Fake；`model_policy_ref` 含 `live`。
3. CI：`MODE=fake` 下既有 pytest / 注入回归绿。
4. 人为短超时：504 `UPSTREAM_TIMEOUT`，前端有文案。

---

## 4. 成本与评测最小要求（本地狗粮）

### 4.1 成本（MVP-5.1 最小）

| 项 | 要求 | 状态 |
| --- | --- | --- |
| ModelRequest 成本字段 | 继续填充 `timeout_ms` / `max_output_tokens` / `max_retries` / `max_cost_usd_per_request`（可 null） | 已有形状；live 须真实赋值 |
| 用量回传 | `TokenUsage` 写入响应 meta / 计量钩子（画像已有 `budget_role`） | 课堂 turn 响应应对齐暴露 usage（若契约已有则填真值） |
| 日预算 | env 可空；有值则超限 → §3 | 数值 **待北辰/云舟**；本版不挡切真 |
| 本地狗粮建议 | 开发者自备 key；README 注明「按量计费、控制回合」 | 文档 |
| 单价表 | 不进仓库 | — |

**不做**：积分扣减、租户级熔断生产化、完整 FinOps 看板。

### 4.2 评测与回归（最小）

| 层 | 资产 | 本版要求 |
| --- | --- | --- |
| CI 确定性 | `eval_ai_injection_v0` + Fake（T8.3） | **保持**；继续 0 外网 |
| 单元 | Fake 扩展 `profile_chat`；Orchestrator factory 单测 | 必做 |
| 契约 | 错误码新增；policy_ref 断言随 MODE | 明镜/玄武 |
| 本地狗粮（人工） | 固定 5 条剧本（下表） | 灵枢/开发者勾选；**不**进 CI 付费调用 |
| 真模型红队 | — | **不做**（灰度前） |

**本地狗粮剧本（最小 5 条）**：

| ID | 面 | 步骤摘要 | 期望 |
| --- | --- | --- | --- |
| DF-01 | 画像 | 选角色 → 聊技术栈 | 非 mock 前缀；profile 有更新迹象 |
| DF-02 | 画像 | 未选角色 Chat | `ROLE_REQUIRED` |
| DF-03 | 课堂 | 确认目标后一回合提问 | 决策+回复均非 Fake 固定稿 |
| DF-04 | 课堂 | 提交可触发 checking 的回答 | Dial/规则仍生效；回复基于 committed decision |
| DF-05 | 失败 | 拔 key 再转 | `MODEL_CONFIG_MISSING`（或等价） |

基线：狗粮通过即「本地可演示」；指标仅作笔记（延迟、是否 429），不设正式 SLO。

### 4.3 Prompt / 评测版本化

| 资产 | 版本字段 | 回退 |
| --- | --- | --- |
| Prompt | `prompt_ref.version` | 保留上一版常量 id |
| model_policy | `*_v0_live` | 可切回 fake 仅测试 |
| 注入集 | `EVAL_SET_VERSION` | 变更必 bump（沿用 T8.3） |

---

## 5. 与穹顶任务拆分的衔接建议

建议穹顶在 `specs/` 总任务表中单列 **AI/LLM** 泳道，依赖关系如下。

### 5.1 建议任务切片

| 任务 ID（建议） | 标题 | 主责 | 依赖 | 完成标准 |
| --- | --- | --- | --- | --- |
| T-LLM-01 | Settings + `.env.example` LLM 字段；`MODE` 启停门禁 | 玄武 + 云舟 | 本规格 §1.2 | 缺 key live 不静默 Fake；prod 禁 fake |
| T-LLM-02 | `OpenAICompatibleModelGateway` + factory | 玄武（灵枢联评接口） | T-LLM-01 | Port 单测 + 可选录制 |
| T-LLM-03 | Prompt registry 最小包（三 role） | 灵枢起草 / 玄武挂接 | T-LLM-02 | 版本化；无密钥 |
| T-LLM-04 | 画像 Chat 切 Gateway | 玄武 | T-LLM-02/03 | 废内联 mock；契约更新 |
| T-LLM-05 | 课堂 Orchestrator 默认 live | 玄武 | T-LLM-02/03 | 废默认 Fake；API 文案 |
| T-LLM-06 | 错误码 + OpenAPI + i18n 映射 | 玄武 + 织梦 | T-LLM-01 | §3 可测 |
| T-LLM-07 | Fake 扩展 profile_chat；CI `MODE=fake` | 玄武 + 明镜 | T-LLM-04 | Hook/CI 绿 |
| T-LLM-08 | README 狗粮步骤 + Compose 说明 | 云舟 + 灵枢 | T-LLM-04/05 | DF-01..05 可跟做 |
| T-LLM-09（P1） | Judge live 开关设计 | 灵枢 | 非阻断 | 仅设计/可选 |

**并行**：镇岳审「密钥仅 env、日志脱敏、prod 禁 Fake」；明镜写 Fake 策略用例；流光/丹青不挡 LLM。

### 5.2 对架构文档的回写建议（`in_progress` 后）

| 回写点 | 内容 |
| --- | --- |
| 01 §5 | 标明 MVP-5.1：画像+课堂 live；Judge 仍可 Fake；`MODEL_GATEWAY_MODE` |
| 01 §5.1 `profile_chat` | 删除「T1.2 可 mock」作为默认；改为「本地 live / CI fake」 |
| OPEN-ITEMS | 可增「Judge 真模型」「日预算数值签字」为开放项（不挡 5.1 收口） |

### 5.3 风险与降级（交接用）

| 风险 | 降级 |
| --- | --- |
| 供应商不稳 / 贵 | 超时与错误可感知；CI Fake；可选小模型 env |
| 结构化解析失败 | 一次修复 / 备模型；仍失败明确 502，不授掌握 |
| 开发者无 key | 懒失败 + 文档；Auth/DB 仍可测 |
| 误开 Fake 当演示 | README + 验收检查 policy_ref |

### 5.4 本规格交付自检

- [x] env / Provider / 画像与课堂路径
- [x] mock 退役清单（必真 / 可留 / Judge 建议）
- [x] 失败行为与错误码
- [x] 成本与狗粮评测最小集
- [x] 穹顶任务切片建议

---

## 6. 角色交接

| 项 | 内容 |
| --- | --- |
| 完成内容 | MVP-5.1 真实 LLM 接入与 Mock 退役规格（过程件） |
| 变更文件 | `docs/initiatives/MVP-5.1/specs/灵枢-MVP-5.1-真实LLM接入与Mock退役规格.md` |
| 验证 | 文档评审；无代码变更 |
| 未执行检查 | 未跑质量 Hook / 未接真供应商 |
| 遗留风险 | Provider 仅 openai_compatible；缺 key 懒失败 vs 启动失败待穹顶拍；新增错误码待契约合入 |
| 下一角色 | **穹顶**（纳入总技术设计与任务拆分）；并行镇岳（密钥/日志）、明镜（CI Fake 用例） |
| 下一步动作 | 穹顶合并本规格任务 ID；北辰收齐后升 `in_progress`；**勿**在准入前编码切真 |

---

## 变更记录

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| 0.1.0 | 2026-09-17 | 首版：对齐 Q1/Q7/Q9；画像+课堂必真；Judge 不强制；env/失败/狗粮/任务切片 |
