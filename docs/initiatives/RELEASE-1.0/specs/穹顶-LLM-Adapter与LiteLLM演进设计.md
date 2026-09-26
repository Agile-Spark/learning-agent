# 穹顶：LLM Adapter 现状与 LiteLLM 演进设计

| 字段 | 内容 |
| --- | --- |
| 文档状态 | LiteLLM 迁移与阶段四清理已完成，进入发布后观察 |
| 版本 | `release-2026-09-25-llm-adapter-litellm-1.0` |
| 角色 | 穹顶（软件架构） |
| 范围 | LearningAgent 后端模型调用、结构化输出、流式输出和 Provider Adapter |
| 生效说明 | 本文记录本地 dev 验收后的最终运行架构与清理结果 |
| 评审结论 | LiteLLM 本地 dev 切换、B-01～B-05 前置证据和阶段四清理已完成 |
| 评审通过 | 用户原话：“评审通过”；获批范围为阶段零同步 POC，不包含流式治理、灰度和旧 Adapter 清理 |
| 阶段零验收 | 用户已确认“阶段零 POC 有条件通过”（2026-09-24）；本地 dev 切换、自动 fallback 和旧 Adapter 清理继续阻断 |
| 阶段一验收 | 用户已确认“阶段一有条件通过”（2026-09-24）；LiteLLM 本地 dev 切换继续阻断，进入阶段二 Transport 接入 |
| 阶段二实施 | 已完成 Transport 接口、LiteLLM 实现、Gateway 注入和生命周期测试 |
| 阶段二验收 | [Transport 接入验收评审](../reviews/穹顶-LiteLLM阶段二Transport接入验收评审.md) 已完成；旧 Transport 已在阶段四删除 |
| 阶段三前置实施 | Fallback Resolver、能力快照、Attempt Ledger、预算对账、观测指标、探针快照、readiness 和 worker fail-closed 门禁已完成 |
| 阶段三前置验收 | [灰度前置验收评审](../reviews/穹顶-LiteLLM阶段三灰度前置验收评审.md) 的 B-01～B-05 已完成并通过本地 dev 验收 |
| 阶段四清理 | 已删除旧 Adapter、HTTPX rollback、旧配置入口、旧测试和旧探针路径；最终清理扫描 `ready=true` |
| 范围修订 | 2026-09-25 用户明确本轮不考虑 staging；所有 LiteLLM 验证、能力探针、账本和回滚演练以本地 dev 为唯一执行环境 |

## 1. 目标与结论

本方案已使用 LiteLLM 作为唯一 Provider 传输层，统一模型和供应商接入路径。

结论：

1. LiteLLM 适合放在 `ModelGateway` 下方的 `ModelTransport` 层。
2. 不应让业务层直接调用 LiteLLM，也不应让 LiteLLM 接管模型输出契约、业务错误码、预算和安全策略。
3. LiteLLM 切换验收完成后删除旧 Adapter、HTTPX rollback 和兼容配置，运行时只保留 LiteLLM 路径。
4. LiteLLM 不能自动解决 Provider 能力不足。当前 `deepseek-flash` 拒绝 `json_schema + strict`，换成 LiteLLM 后仍须遵守该 Provider 的能力限制。
5. 当前结构化流式路径需要先明确：Provider 不支持结构化流式时，应使用非流式调用完成校验，再由应用层投影 SSE。
6. 阶段零 POC 只验证同步 `complete()`；后续阶段已补齐 Transport 元数据、契约校验、usage、错误映射、流式边界和本地 dev 切换验收。
7. 流式边界治理是同步 POC 之后、LiteLLM 灰度之前的独立前置阶段，不能与 POC 混为同一验收项。
8. LiteLLM 完成最终切换后，删除旧 OpenAI-compatible Adapter、Factory 分支、专用配置、测试和探针路径；运行时不保留兼容逻辑。

## 2. 当前架构

当前 LLM 实现由以下部分组成：

| 层 | 代码 | 职责 |
| --- | --- | --- |
| Application 调用层 | `backend/app/application/model_call.py` | 按角色发起调用、一次结构修复、截断检查和业务层解析 |
| Model Gateway Port | `backend/app/ports/model_gateway.py` | 定义 `ModelRequest`、`ModelResponse`、`TokenUsage` 和 Gateway 协议 |
| Gateway Factory | `backend/app/adapters/llm/factory.py` | 根据 `MODEL_GATEWAY_MODE` 选择 Fake、Recorded 或 Live |
| Prompt Registry | `backend/app/adapters/llm/prompt_registry.py` | 管理角色、Prompt 版本和 Policy Ref |
| Contract Runtime | `backend/app/contracts/model_outputs/` | Registry、Schema、Provider 能力编译和 Pydantic 校验 |
| Contract Bridge | `backend/app/adapters/llm/contract_validation.py` | 将 Contract Runtime 错误映射成 `AppError` |
| Live Transport | `backend/app/adapters/llm/litellm_transport.py` | LiteLLM 调用、Provider 元数据、usage 和错误映射 |
| Fake Gateway | `backend/app/adapters/llm/fake_model.py` | 确定性测试结果，并复用契约校验 |
| Recorded Gateway | `backend/app/adapters/llm/recorded_model.py` | Fixture 回放，并拒绝未知 Fixture 的静默 fallback |
| Visible Stream | `backend/app/application/visible_stream.py` | 过滤可见字段、输出增量并等待终端结果 |

### 2.1 当前组件图

```mermaid
flowchart LR
    subgraph APP["Application / 业务层"]
        Goal["GoalService\n诊断追问 / 课纲生成"]
        Profile["ProfileService\n画像聊天 / 摘要"]
        Classroom["Classroom Graph\n教学决策 / 教学回复"]
        Call["call_json_role"]
        Visible["consume_model\nVisible Stream"]
    end

    subgraph PORT["Model Gateway Port"]
        Request["ModelRequest\nrole / context / policy / ContractRef"]
        Response["ModelResponse\nstructured / usage / validated_output"]
        GatewayPort["ModelGateway Protocol"]
    end

    subgraph FACTORY["Gateway Factory"]
        Factory["build_model_gateway\nget_model_gateway"]
        Fake["FakeModelGateway"]
        Recorded["RecordedModelGateway"]
        Live["LiteLLMTransport"]
    end

    subgraph CONTRACT["Model Output Contract"]
        Registry["Contract Registry"]
        Compile["compile_response_format"]
        Validate["decode_and_validate\nPydantic 校验"]
        Capability["ProviderCapabilities"]
    end

    subgraph LIVE["LiteLLM Transport 内部"]
        Prompt["Prompt Registry\nPromptRef / PolicyRef"]
        Build["构造 messages"]
        Parse["JSON 提取与解析"]
        Retry["一次修复请求"]
        Fallback["可选 fallback model"]
        Usage["usage / request id 映射"]
        HTTP["LiteLLM completion\n同步请求 / 事件归一化"]
    end

    subgraph PROVIDER["外部 Provider"]
        DeepSeek["DeepSeek"]
        Other["其他 LiteLLM Provider"]
    end

    Goal --> Call
    Profile --> Call
    Classroom --> Call
    Call --> Request
    Call --> Visible
    Visible --> GatewayPort

    Factory --> GatewayPort
    Factory --> Fake
    Factory --> Recorded
    Factory --> Live
    Fake --> Validate
    Recorded --> Validate

    Live --> Prompt
    Live --> Build
    Live --> Capability
    Capability --> Compile
    Compile --> Live
    Live --> HTTP
    HTTP --> DeepSeek
    HTTP --> Other
    HTTP --> Parse
    Parse --> Retry
    Retry --> Parse
    Parse --> Fallback
    Fallback --> HTTP
    Parse --> Usage
    Usage --> Validate
    Validate --> Response
    Response --> Visible
    Visible --> Goal
    Visible --> Profile
    Visible --> Classroom
```

## 3. 当前请求流程

### 3.1 通用流程

```mermaid
sequenceDiagram
    participant A as Application
    participant C as call_json_role
    participant V as consume_model
    participant G as ModelGateway
    participant R as Contract Runtime
    participant P as Provider

    A->>C: role + context + ContractRef
    C->>V: consume_model(ModelRequest)
    V->>G: stream() 或 complete()
    G->>R: resolve ContractRef
    R-->>G: response_format
    G->>P: Chat Completions 请求
    P-->>G: JSON 或 SSE 内容
    G->>G: 提取内容、usage、request id
    G->>R: decode_and_validate()
    R-->>G: ValidatedOutput
    G-->>V: ModelResponse
    V-->>A: 完整结构或可见 SSE
```

### 3.2 创建 Goal 后的诊断追问

1. `POST /goals` 只创建 Goal，不调用模型。
2. 前端随后请求 `POST /goals/{id}/diagnostic/followups`。
3. `ensure_pending_question()` 调用 `call_json_role()`。
4. `call_json_role()` 创建 `ModelRequest`，角色为 `diagnostic_followup`。
5. `consume_model()` 当前会优先发现并调用 Gateway 的 `stream()`。
6. Live Adapter 根据 `DiagnosticFollowup` 契约编译 `response_format`。
7. 当前契约默认要求 `strict`，而探针确认 `deepseek-flash` 不支持 `json_schema + strict`。
8. 如果本地 dev 能力探针已确认 Provider 支持 `json_object`，必须显式设置 `MODEL_OUTPUT_ENFORCEMENT=json_object`；运行时选择注册的 `1.json_object` 契约变体，并继续执行同一 Pydantic 校验。
9. 未设置该显式策略时，请求在发送给 Provider 前抛出 `MODEL_STRUCTURED_OUTPUT_UNSUPPORTED`。

因此，当前错误的根因是 **契约 enforcement 与 Provider 能力不匹配**，不是 HTTP 客户端或前端创建 Goal 失败。能力探针不会自动改写契约策略。

## 4. 当前实现的优点

### 4.1 Gateway 与业务已有隔离

业务层依赖 `ModelGateway` 和 `ModelRequest`，没有直接依赖 `httpx` 或供应商 SDK。

### 4.2 Fake、Recorded、Live 共享契约校验

Fake 和 Recorded 都调用 `validate_response_if_requested()`，测试结果与生产结果经过相同的 Contract Runtime。

### 4.3 严格模式默认 fail-closed

Provider 不支持契约要求时，系统不会静默退回自由文本，也不会在 live 模式下切到 Fake。

### 4.4 Prompt 和 Contract 有版本

`PromptRef`、`PolicyRef` 和 `ContractRef` 支持记录模型行为所依赖的版本。

### 4.5 可见字段有白名单

`VisibleGrowth` 只尝试输出允许的用户字段，例如 `question`、`assistant_message` 和 `lesson_script`，不会直接转发完整 Provider 响应。

## 5. 当前架构问题

### 5.1 LiteLLM Transport 职责边界

当前 Factory 只创建 `LiteLLMTransport`，由 `TransportModelGateway` 负责请求预算、能力快照、契约校验、日志和 Attempt Ledger；LiteLLM Transport 只负责 Provider 调用、响应归一化、usage 和 request id 映射。

### 5.2 Fallback 策略没有统一决策入口

历史实现会在首次响应无法解析、一次修复仍失败且配置了 `MODEL_FALLBACK_NAME` 时自动调用备用模型。现已加入 `FallbackPolicyResolver`：只有 `ModelRequest.fallback_model_policy_ref` 显式引用已注册策略，且策略允许对应错误时，才允许模型 fallback；Transport fallback 还必须满足 `dispatch_state=not_sent`。

目标实现必须引入统一的 `FallbackPolicyResolver`，明确：

- 哪些错误允许 repair，哪些错误允许 fallback；
- fallback 是否允许跨模型或跨 Transport；
- fallback 是否计入同一个 request budget；
- 每次 attempt 的模型、request id、usage、成本和终态；
- contract mismatch 是否允许 fallback，不能与 JSON parse failure 混为一类。

Fallback 不按“Provider 是否接受请求”简单二分，而按请求派发状态判断：

```text
created → admitted → dispatching → sent → headers_received → body_started → terminal
```

只有能证明 `dispatch_state=not_sent` 时，才允许自动切换 Transport。请求已发送但结果未知、已收到响应头、已开始流式响应或已产生 usage 时，禁止自动切回或重复调用。

### 5.3 Streaming 没有进入正式 Port

`ModelGateway` 当前只声明 `complete()`，但 `consume_model()` 使用 `getattr()` 动态判断是否存在 `stream()`。

结果是：

- 类型系统无法表达某个 Gateway 是否支持流式；
- Fake、Recorded、Live 的流式语义不一致；
- 结构化调用和文本调用没有明确的流式路由。

### 5.4 结构化流式与非流式没有明确路由

当前只要 Gateway 有 `stream()`，结构化请求就会尝试流式。Provider 不支持结构化流式时，调用直接失败，而不是自动执行：

```text
complete → validate → project SSE
```

`streaming_mode` 采用以下枚举：

| 模式 | 行为 |
| --- | --- |
| `disabled` | 只调用 `complete()`，不发送增量 |
| `provider_stream` | Provider 直接流式，终端完成契约校验 |
| `validated_projection` | `complete() → validate() → project SSE` |

当前 DeepSeek `json_object` 能力使用 `validated_projection`，不要求 Provider 支持结构化流式。

### 5.5 增量字段在最终契约校验前已经发送

`VisibleGrowth.feed()` 会在 JSON 尚未完成时输出允许字段的增量，完整校验在终端响应阶段进行。

这是一种“白名单预览”语义，不是“先完整校验、再流式”。本方案采用以下终端事件约定：

```text
delta       可见字段增量
done        已验证并允许提交的 snapshot
error       错误码、是否可重试和 partial_output_discarded
cancelled   客户端断线或主动取消
```

`done` 之前不得写入 Goal、Run、pending question 或其他权威状态。已发送增量遇到失败时，客户端必须收起本次增量；不要求重复调用 Provider。客户端断线只触发取消标记，Transport 不得把未验证结果提交为成功。

### 5.6 业务层仍保留 `parse` 回调

`call_json_role()` 同时使用 `ContractRef` 和业务层 `parse=...`。这会产生重复校验入口，长期可能出现 Contract Runtime 与业务解析规则不一致。

### 5.7 Provider 能力仍是静态配置

能力仍可由 `MODEL_STRICT_JSON_SCHEMA`、`MODEL_JSON_OBJECT` 和 `MODEL_STREAMING_STRUCTURED` 提供迁移期默认值；运行时已增加带 provider、model、endpoint 指纹、Transport、LiteLLM 版本、证据版本和有效期的 `CapabilitySnapshot`。注入快照存储后，缺失、过期、探针失败或证据版本不匹配均 fail-closed。

目标能力快照契约至少包含：

```json
{
  "provider": "openai",
  "model": "deepseek-flash",
  "endpoint_fingerprint": "sha256:...",
  "transport": "litellm",
  "litellm_version": "x.y.z",
  "capabilities": {
    "strict_json_schema": false,
    "json_object": true,
    "tool_call": false,
    "streaming_structured": false
  },
  "probed_at": "2026-09-24T...",
  "evidence_version": "probe-v1",
  "expires_at": "2026-10-01T...",
  "failure_policy": "fail_closed",
  "probe_attempts": 3,
  "probe_consistent": true
}
```

快照不得保存 API Key；endpoint 保存规范化地址或指纹。`probe_attempts` 和 `probe_consistent` 必须随 durable snapshot 保存；任一轮探针失败、结果不一致或 `probe_consistent=false` 时，strict 和结构化流式能力在快照过期、探针失败或证据版本不匹配时默认 fail-closed。

输出 enforcement 也必须是部署配置和快照共同满足的显式契约：`MODEL_OUTPUT_ENFORCEMENT=strict` 使用原始契约，`MODEL_OUTPUT_ENFORCEMENT=json_object` 使用对应的 `*.json_object` 注册变体。readiness 会校验所选 enforcement 是否被当前快照支持；不会根据探针结果静默降级。

### 5.8 Provider 扩展入口已下沉到 LiteLLM Transport

Provider-specific 参数由 `ProviderRequest.provider` 透传给 LiteLLM；模型和 Provider 使用 LiteLLM 原生语义，Factory 不再保留旧 Adapter、HTTPX rollback 或旧 Provider 标识分支。

## 6. LiteLLM 的适配位置

### 6.1 目标架构

```mermaid
flowchart LR
    App["Application"] --> Gateway["Contract-aware ModelGateway"]
    Gateway --> Policy["Request Policy\ntimeout / retry / repair / budget"]
    Gateway --> Contract["Contract Runtime\nSchema / Validate / ValidatedOutput"]
    Gateway --> Transport["ModelTransport"]

    Transport --> Lite["LiteLLMTransport"]

    Lite --> Providers

    Gateway --> Stream["Stream Projection\nvalidated structured / text stream"]
```

LiteLLM 只负责 `ModelTransport` 相关能力：

- Provider 请求参数转换；
- 供应商认证参数适配；
- 基础响应对象归一化；
- 同步、异步和基础流式接口；
- Provider 特定异常的基础归一化。

LearningAgent 必须继续负责：

- `ContractRef`、Schema Hash 和 Pydantic 校验；
- ProviderCapabilities 和能力证据；
- strict / json_object 是否允许；
- 一次结构修复；
- 业务 fallback policy；
- 预算、错误码、日志和安全字段过滤；
- 是否允许将结构化结果投影为 SSE。

### 6.2 最终运行态

迁移期可以暂时同时存在 HTTPX 和 LiteLLM Transport，但最终发布版本只保留以下路径：

```mermaid
flowchart LR
    App["Application"] --> Gateway["Contract-aware ModelGateway"]
    Gateway --> Contract["Contract Runtime"]
    Gateway --> Policy["Fallback / Attempt / Budget Policy"]
    Gateway --> Lite["LiteLLMTransport"]
    Lite --> Providers["Provider APIs"]
    Gateway --> Stream["Validated Stream Projection"]
```

最终运行态不包含 HTTPX Transport、旧 Provider 分支、旧能力开关或同版本内的兼容 fallback。

### 6.3 不建议的接法

不建议让业务直接调用：

```text
Application → litellm.completion()
```

这样会导致：

- Provider SDK 类型进入业务层；
- Contract Runtime 被绕过；
- 不同角色各自维护 response_format；
- LiteLLM 重试和应用重试叠加；
- 错误码和成本统计不一致；
- Fake / Recorded / Live 无法共享相同验证路径。

## 7. LiteLLM 引入后的风险控制

| 风险 | 控制措施 |
| --- | --- |
| LiteLLM 版本改变 Provider 行为 | 锁定版本，升级必须跑 Provider 回归矩阵 |
| LiteLLM 重试与应用重试叠加 | LiteLLM Transport 默认关闭重试，由 Application Policy 统一控制 |
| fallback 绕过严格契约 | fallback 只能通过 `fallback_model_policy_ref` 显式触发 |
| Provider 对 `response_format` 支持不一致 | 继续使用能力探针和显式 `ProviderCapabilities` |
| callback 或 debug 日志泄露 prompt | 禁用未审查 callback 和完整请求体日志；删除响应 preview |
| cost map 不完整或过期 | 预算以本项目 usage 和配置为准，LiteLLM cost 仅作辅助 |
| 自定义 OpenAI-compatible endpoint | 明确 model 前缀、`api_base` 和能力声明，不能仅凭 URL 推断 |
| 新增大型依赖和供应链风险 | 检查锁文件、许可证、漏洞、启动耗时和镜像体积；灰度前提交 pip-audit、OSV 和 SBOM 报告目录，报告解析失败必须 fail-closed |

### 7.1 Attempt 与 Transport fallback 门禁

每次模型尝试必须生成独立 `attempt_id`，并记录：

```text
attempt_id
model
transport
dispatch_state
provider_request_id
usage
cost_reserved
cost_actual
terminal_status
```

LiteLLM → HTTPX 只允许在 `dispatch_state=not_sent` 且 Transport 能证明没有发出请求时切换。连接超时、写入超时、响应解析失败、流中途断开和结果未知都不得自动切回。

### 7.1.1 Transport 元数据契约

`attempt_id` 由 Gateway 在调用 Transport 前生成；`dispatch_state` 只能由 Transport 更新。Transport 必须在成功和失败路径都返回 Attempt 元数据，不能让 Gateway 根据异常类型猜测“请求是否已发送”。

```python
class DispatchState(str, Enum):
    NOT_SENT = "not_sent"
    DISPATCHING = "dispatching"
    SENT = "sent"
    RESPONSE_STARTED = "response_started"
    COMPLETED = "completed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class AttemptMeta:
    attempt_id: str
    transport: str
    model: str
    dispatch_state: DispatchState
    provider_request_id: str | None
    usage: TokenUsage | None
    cost_reserved: Decimal | None
    cost_actual: Decimal | None
    terminal_status: str


@dataclass(frozen=True)
class ProviderResponse:
    content: str
    attempt: AttemptMeta


class ProviderTransportError(Exception):
    attempt: AttemptMeta
```

只有 Transport 能证明“尚未开始发送”或“请求尚未写出”时，才可以返回可切换的 `NOT_SENT`。写入超时、结果未知、响应解析失败和流中途断开必须返回 `UNKNOWN` 或已发送状态。POC 可以先将元数据写入结构化日志和测试结果；持久化 Attempt Ledger、预算预扣和实际成本对账属于灰度前置条件。

当前前置实现已提供 `AttemptLedger` Port、`InMemoryAttemptLedger` 和基于既有 `durable_record` 的持久化适配器，并由 `TransportModelGateway` 在成功、Transport 异常和流终态记录 Attempt。持久化账本、预算预扣和成本对账已经落地，但尚未接入本地 dev 切换配置。

应用层结构修复属于同一业务请求的后续 Attempt：`call_json_role()` 复用首个请求的 `request_id`，并通过 `structured_output_recovery_v1` 显式解析 repair policy；每次底层 Transport 调用仍使用独立 `attempt_id`，因此预算、账本和重试上限可以按请求聚合。

### 7.2 日志门禁

禁止记录 Provider 原文、用户 prompt、reasoning 和响应 preview。解析失败日志只保留：

```text
role
contract_ref
schema_hash
finish_reason
content_length
provider
model
attempt_id
provider_request_id
error_code
```

生产环境不启用原文采样；若需要内容关联，使用服务端密钥保护的 HMAC，不能使用普通 hash 代替脱敏。

### 7.3 依赖与运行门禁

LiteLLM 引入前必须完成：

- 精确版本写入 `pyproject.toml` 和 `uv.lock`；
- 锁定版本的许可证和传递依赖审查；
- 当前镜像体积、依赖树和冷启动基线记录；
- 允许增量由运维评审确认，不在 POC 中临时放宽；
- CI 执行锁文件一致性、依赖安全、Transport 契约和 Provider mock 回归；
- 本地 dev 提供 LiteLLM / HTTPX 切换与回滚配置。

## 8. 分阶段实施方案

### 阶段零：LiteLLM 同步 POC

阶段零只验证 LiteLLM Transport 的同步 `complete()`，Transport 只实现 `complete()`；不进入 Provider streaming 或前端 SSE。

范围：

1. 单一 Provider、单一模型和固定能力快照；
2. `LiteLLMTransport.complete()` 请求参数和 `response_format` 传递；
   对 DeepSeek endpoint 必须与能力探针保持同一请求映射（`temperature=0.2`、`extra_body.thinking=disabled`）；本地 dev 使用 `--stability-attempts` 连续探测，任一轮出现非预期 HTTP 错误或结果不一致均生成 `probe_status=failed`，不得导入能力快照；
3. `ProviderResponse`、`AttemptMeta`、usage、request id 和错误映射；
4. Contract Runtime 的 decode、validate 和失败分类；
5. LiteLLM Transport 默认关闭 retry，不执行自动跨 Transport fallback。

验收：

- 同一请求最多一次 Provider 调用；
- strict、json_object、不支持、超时、非法 JSON 和 usage 缺失有 Mock 测试；
- `dispatch_state` 和 `attempt_id` 在成功、失败和未知结果路径均可观测；
- POC 不改变现有 Gateway、前端 SSE 或生产配置。

### 阶段一：修正 Gateway 流式边界

阶段一是同步 POC 之后、LiteLLM 灰度之前的独立前置阶段。

当前实施状态：核心路由和事件边界已实现，用户已确认阶段一有条件通过；实现证据为 `backend/app/ports/model_gateway.py`、`backend/app/application/visible_stream.py`、`backend/app/api/stream_turn.py` 和 `backend/tests/test_streaming_boundary.py`。

1. 将 `stream()` 纳入正式 Port，或新增 `StreamingModelGateway` Protocol。
2. 在 `ModelRequest` 中增加明确的 `streaming_mode`，区分文本流、结构化流和非流式。
3. Provider 不支持结构化流式时，走 `complete → validate → project SSE`。
4. 固定 `streaming_mode` 枚举和 `delta/done/error/cancelled` 事件语义。
5. 明确增量失败时客户端收起本次内容，且权威状态只在 `done` 后提交。

验收：

- DeepSeek `json_object` 非流式结构化调用可以成功完成校验；
- 结构化流式能力关闭时不再直接抛出错误；
- Provider 不支持的严格契约仍 fail-closed；
- 失败流不会写入 pending question、Goal、Run 或其他权威状态。
- 客户端断线不会触发第二次 Provider 调用或未授权提交。

### 阶段二：抽出 ModelTransport

新增内部接口：

```python
class ModelTransport(Protocol):
    def complete(self, request: ProviderRequest) -> ProviderResponse: ...
    def stream(self, request: ProviderRequest) -> Iterator[ProviderEvent]: ...
    def close(self) -> None: ...
```

POC 与首版 Transport 采用同步接口。现有 SSE 通过生成线程执行同步 Transport；`acomplete()` / `astream()` 留到原生异步路由有明确需求后再增加。Transport 接收请求级 timeout，并通过 `close()` 接收生命周期关闭信号；取消检查继续由应用层在事件消费边界执行，原生异步取消传播列为阶段三前置项。

实现：

- `LiteLLMTransport`：封装 LiteLLM 调用和 Provider 响应映射。

`MODEL_TRANSPORT=litellm` 是唯一 live Transport；Factory 和 worker readiness
不再保留旧 Transport 选择或灰度开关分支。

当前阶段二实现：

- `backend/app/ports/model_transport.py` 冻结 `ProviderRequest`、`ProviderResponse`、`ProviderEvent`、`AttemptMeta` 和 `ProviderTransportError`；
- `backend/app/adapters/llm/litellm_transport.py` 只实现同步 `complete()`，固定 `num_retries=0`，streaming 明确 fail-closed；
- `backend/app/adapters/llm/transport_gateway.py` 负责请求构造、response format 编译、Contract Runtime 校验、错误和 Attempt 元数据映射；
- `TransportModelGateway` 通过构造注入使用 LiteLLM Transport，Factory 已完成切换。
- Factory 缓存提供 `close_model_gateway()`；agent worker 退出时调用该钩子，LiteLLM Transport 的 `close()` 保持幂等无本地资源语义。

验收：

- Contract Runtime 不导入 LiteLLM 或 Provider SDK；
- Fake、Recorded 和 LiteLLM 使用同一个 Gateway 验证路径；
- usage、request id、timeout 和异常都能映射到现有 Port 类型。
- 同步 Transport 的客户端、连接池和 `close()` 生命周期有明确归属。

阶段二专项验证记录：

- `uv run pytest tests/test_transport_gateway.py tests/test_litellm_transport.py`：14 passed；
- `uv run pytest tests/test_streaming_boundary.py tests/test_model_gateway_factory.py tests/test_transport_gateway.py tests/test_litellm_transport.py`：定向回归通过；
- `uv run ruff check app tests/test_transport_gateway.py tests/test_litellm_transport.py`：通过；
- `uv run mypy app/adapters/llm app/ports/model_transport.py`：通过；
- `uv run lint-imports`：4 个模块边界契约通过。

阶段二边界：Provider streaming 仍按能力快照和事件协议 fail-closed；跨 Transport fallback 已删除，回滚只使用上一版构建产物。

### 阶段三：LiteLLM 本地 dev 切换验证

当前状态：本地 dev 切换已完成。Fallback Resolver、能力快照运行时校验、显式 output enforcement 变体、Attempt Ledger、预算对账、探针快照、readiness、供应链和回滚证据均已通过；Factory 只创建 LiteLLM Transport，旧 Transport 和兼容配置已清理。

`agent_worker` 在装配教学图前重新读取匹配的 durable capability snapshot 并执行 readiness；快照缺失、过期、身份不匹配或严格持久化/费率配置不完整会拒绝启动。

默认运行态保持 worker-only；本地调试若显式设置 `LOCAL_DIRECT_MODEL_ACCESS=1`，且 `APP_ENV` 属于 local/development/dev/test，Factory 才允许 API 直连 LiteLLM。该例外只用于本地联调，生产环境和未显式开启时仍拒绝 API 构造 Live Gateway。

本地 dev 执行使用 `scripts/check_litellm_gray_evidence.py` 汇总安全配置指纹、readiness、能力快照、指标基线、durable ledger、回滚演练和 `pip-audit`/OSV/SBOM 报告，输出版本化证据 JSON；使用 `scripts/check_litellm_durable_ledger.py` 脱敏查询 `Capability`、`Attempt`、`Budget` 三类 `durable_record`，将 `--require-nonempty` 输出通过 `--durable-ledger-report` 纳入统一门禁，使用 `--rollback-report` 校验零 Provider 调用和三种 dispatch 状态场景均通过，作为导入快照和真实调用后的持久化准入门；任一输入缺失或解析失败均返回非零，不得继续切换 Factory。

部署前使用 `scripts/fingerprint_litellm_gray_config.py` 归档非敏感配置指纹；证据只包含 provider/model、Transport、endpoint fingerprint、LiteLLM 版本和配置哈希，不包含密钥、原始 endpoint 或费率值。

能力探针固定通过 `litellm.completion` 发送 strict、json_object 和 streaming probes，并透传 LiteLLM 原生 `provider`。

1. 通过 LiteLLM provider/model 配置选择 Provider。
2. 先覆盖 `profile_chat` 和 `diagnostic_followup`。
3. 再覆盖 syllabus 和 classroom。
4. 每个 Provider/model 运行 capability probe。
5. 记录延迟、token、错误码、Provider request id 和成本。
6. 只允许 `dispatch_state=not_sent` 的 Transport 切换；其他失败不得重复调用。
   回滚证据来自上一版已验收构建产物的健康检查和成本验证；最终版本不保留运行时 Transport fallback。
7. LiteLLM 成本表默认使用随包本地版本，禁止导入阶段隐式访问远程成本表；实际预算以应用费率账本为准。
8. 通过低基数指标记录 attempt、请求延迟、错误终态、usage 和 reserved/actual cost；告警阈值先由本地 dev 实测并记录基线。
   使用 `scripts/check_litellm_observability_baseline.py` 读取脱敏 Prometheus 快照，计算 LiteLLM p50/p95、错误率和成本累计；样本不足、延迟或错误率超阈值时返回非零，不得作为切换证据。提交统一证据包时通过 `check_litellm_gray_evidence.py --metrics-file` 将该结果纳入 `ready` 门禁。

验收：

- 同一 ContractRef 的四种 Gateway 输出结构一致；
- strict、json_object、不支持、截断、非法 JSON 和一次修复均有测试；
- LiteLLM 在未发送请求时可切回 HTTPX；响应已开始或结果未知时不得切回；
- 没有重复重试或重复模型调用。

### 阶段四：最终切换后的清理与收口

阶段四已在 LiteLLM 本地 dev 切换验收通过后完成。最终运行态只保留 LiteLLM Transport、Contract Runtime、Fake Gateway 和 Recorded Gateway；不保留旧 Adapter 的运行时兼容分支。

#### 4.1 删除代码路径

清理结果：

- 已删除旧 Adapter、HTTPX rollback Transport、旧导出和双 Transport 选择分支；
- 已删除旧 Adapter 专用的请求、SSE、解析和连接池路径；
- Fallback 仅保留显式 Policy 驱动的应用层 repair/fallback。

#### 4.2 清理配置与运行入口

已完成：

- Provider 配置已改为 LiteLLM provider/model 语义；
- `MODEL_FALLBACK_NAME` 入口已删除，备用调用统一由 Fallback Policy 控制；
- `.env.example`、README、启动检查和部署清单已更新；
- 旧 Adapter 专用 healthcheck、诊断命令和环境变量说明已删除。

`MODEL_BASE_URL` 作为 LiteLLM 的通用 `api_base` 配置保留，不绑定特定 Adapter。

LiteLLM 原生 Provider 可以使用其默认 endpoint，因此 `MODEL_BASE_URL` 对这类 Provider 可为空；自定义 endpoint 通过通用 `api_base` 传入，并将 endpoint 指纹纳入能力快照身份。

#### 4.3 清理测试、探针和评审证据

已完成：

- 已删除直接实例化旧 Adapter 的测试；
- 已删除仅验证旧 Adapter 细节的测试；
- 将等价场景迁移到 `LiteLLMTransport` 的 mock/recorded 测试；
- 删除旧 Adapter 专用的 Provider probe；
- 将能力探针改为 LiteLLM provider/model 维度，并保留版本化能力快照；
- 更新 `raw_model_ref`、Provider 名称、错误映射和 usage 断言；
- 更新活动中的 README、部署文档和技术设计引用。

`docs/releases/` 中的历史冻结文档不作为运行时兼容代码，不回写、不改写；活动代码和活动配置已不再提供旧 Adapter 运行路径。

#### 4.4 依赖与文件收口

旧 Adapter 专用依赖、空目录、死代码、旧 fixture、旧脚本和未引用导出已清理；`httpx` 仍由沙箱和其他 HTTP 调用使用，因此保留直接依赖。

#### 4.5 回滚方式

最终切换后不保留同一版本内的 HTTPX fallback 或旧配置分支。回滚只能通过部署上一版已验收的镜像、构建产物或 Git 版本完成，不通过运行时兼容逻辑完成。

#### 4.6 最终清理验收

- 使用 `uv run --project backend python backend/scripts/check_litellm_final_cleanup.py --root .` 执行活动代码静态扫描，结果为 `ready=true`。
- 活动代码中不存在 `OpenAICompatibleModelGateway`、`HttpxOpenAICompatibleTransport` 和 `openai_compatible` 运行时分支；
- Factory 只创建 LiteLLM Live Transport，Fake/Recorded 仍用于测试和回放；
- `MODEL_FALLBACK_NAME`、旧 Provider 能力开关和旧 Adapter 专用入口已移除；
- LiteLLM Contract、Attempt、能力快照、日志和成本回归全部通过；
- 后端质量门禁、依赖门禁、本地 dev 验收和本地回滚演练通过；
- 最终版本不包含旧 Adapter 的兼容逻辑代码。

## 9. 任务拆分

| 任务 | 负责人 | 输入 | 输出 | 验收条件 |
| --- | --- | --- | --- | --- |
| T-AI-LLM-01 | 玄武 | 当前 Gateway 与 Contract Runtime | `ModelTransport` 接口和 LiteLLM 实现 | 现有测试保持通过 |
| T-AI-LLM-02 | 灵枢 | Provider 能力矩阵和角色契约 | strict / json_object / streaming 策略 | 不允许隐式降级 |
| T-AI-LLM-03 | 玄武 | LiteLLM 版本和模型清单 | `LiteLLMTransport` | complete、stream、usage、异常映射通过 |
| T-AI-LLM-04 | 明镜 | Gateway 契约测试 | Transport 一致性和故障矩阵 | Fake / Recorded / LiteLLM 结果一致 |
| T-AI-LLM-05 | 云舟 | 运行环境和镜像 | 依赖、锁文件、健康检查和回滚配置 | 本地 dev 可切换并可回滚 |
| T-AI-LLM-06 | 镇岳 | 日志和供应商边界 | callback、敏感字段和依赖安全审查 | 不输出 prompt、token、响应原文 |
| T-AI-LLM-07 | 玄武 / 云舟 | LiteLLM 本地 dev 验收结果 | 旧 Adapter、配置、测试、探针和文档清理 | 已完成；活动代码无兼容分支，上一版部署产物可回滚 |

## 10. ADR 候选决策

### ADR-LLM-01：LiteLLM 只作为 Transport

**决策建议：接受。** LiteLLM 不进入 Application、Contract Runtime 或业务模块。

### ADR-LLM-02：应用层统一重试和修复

**决策建议：接受。** LiteLLM Transport 默认关闭重试，避免重试次数相乘和预算失真。

### ADR-LLM-03：结构化输出能力不由 LiteLLM 自动推断

**决策建议：接受。** Provider/model 能力必须来自配置、探针或人工复核证据。LiteLLM 的参数支持不能替代真实 Provider 能力证据。

### ADR-LLM-04：结构化非流式结果允许应用层投影 SSE

**决策建议：采用。** `validated_projection` 使用 `complete → validate → project SSE`，终端事件固定为 `delta/done/error/cancelled`；失败收起增量，`done` 前不写权威状态。

### ADR-LLM-05：Fallback 由统一 Policy Resolver 决定

**决策建议：采用。** `MODEL_FALLBACK_NAME` 不再直接触发备用调用。只有显式 policy 允许时才可 repair 或 fallback，并且每次 attempt 计入同一预算。

### ADR-LLM-06：能力快照是 Provider 能力的运行时证据

**决策建议：采用。** 能力绑定 provider、model、endpoint、Transport 和证据版本；快照过期或探针失败时，strict 与结构化流式能力 fail-closed。

### ADR-LLM-07：跨 Transport fallback 只允许在未发送状态

**决策建议：采用。** 请求已发送但结果未知时禁止切回，避免重复计费、输出不一致和重复修复。

## 11. 评审结论

当前架构的核心方向正确：

```text
业务 → ModelGateway → Contract Runtime → Provider Adapter
```

需要重构的是 Live Adapter 内部职责和流式能力建模，而不是推翻 Gateway。

本轮评审结论：

```text
LiteLLM POC：已完成
LiteLLM 本地 dev 切换：已通过
自动 Transport fallback：不保留，回滚使用上一版构建产物
阶段四旧 Adapter 清理：已完成
```

开发准入矩阵：

| 阶段 | 允许范围 | 必须满足 |
| --- | --- | --- |
| LiteLLM POC | 同步 `complete()` | `ProviderResponse`、`AttemptMeta`、Contract 校验、usage 和错误映射 |
| 流式治理 | 不纳入 POC | `streaming_mode`、`validated_projection`、事件协议、取消和权威状态边界 |
| LiteLLM 本地 dev 切换 | 已通过 | Fallback Policy、能力快照、Attempt Ledger、日志清理、依赖和回滚门禁 |
| 删除旧 Adapter | 已完成 | 完整回归、本地 dev、成本、重复调用、清理验收和上一版部署产物回滚证明 |

POC 仅限单一 Provider/model、同步 `complete()`、固定能力快照、Mock/受控 Provider 回归和错误/usage 映射验证。后续阶段已完成 fallback policy、结构化流式终端语义、能力快照、Attempt Ledger、日志清理、Transport 生命周期、依赖门禁、本地 dev 切换和阶段四清理；回滚只使用上一版部署产物。

LiteLLM 可以降低 Provider 适配代码量，但不能替代模型输出契约、能力探测、预算、错误码和安全边界。
