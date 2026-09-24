# 穹顶：模型输出契约与 Structured Output 最终方案

## 1. 结论

当前模型输出链路可以工作，但契约分散在 Prompt、业务 `parse_*` 函数和 Provider Adapter 中：

- Provider 请求固定使用 `response_format: {"type": "json_object"}`，没有携带具体 JSON Schema。
- `call_json_role` 接收业务层解析函数，模型输出格式和业务用例耦合。
- `syllabus_v1.py` 同时承担模型契约、领域规则和部分产品语义。
- Adapter 的 `_normalize_structured` 会按角色改写原始结果，存在契约边界不清晰的问题。

最终方案是增加独立的模型输出契约包，由 Pydantic 定义版本化契约，并由 Model Gateway 根据 Provider 能力编译 Structured Output 请求。业务服务只接收已验证的类型化结果，不再接收 raw dict 或传入解析函数。

## 2. 边界与依赖

新增公共包：

```text
backend/app/contracts/model_outputs/
├── __init__.py
├── refs.py
├── definitions.py
├── registry.py
├── registry_defaults.py
├── runtime.py
├── errors.py
├── diagnostic.py
├── syllabus.py
├── profile.py
└── classroom.py
```

依赖方向固定为：

```text
contracts/model_outputs → Pydantic、Python 标准库
Model Gateway           → contracts/model_outputs
application             → contracts/model_outputs + domain mapper
api                     → application / public response DTO
```

契约包不得依赖 FastAPI、数据库、Provider SDK、业务 Store 或具体领域 Service。API 返回 DTO 与模型内部输出 DTO 分离，不能直接复用模型契约作为公开响应。

## 3. 契约模型

每个模型角色拥有不可变的 `ContractRef`：

```python
ContractRef(id="SyllabusDraft", version="1")
```

对应的 `ContractDefinition` 至少包含：

- `model`: Pydantic `BaseModel` 类型；
- `ref`: 契约 ID 与版本；
- `schema_hash`: 规范化 JSON Schema 的 SHA-256；
- `format_kind`: `structured_json`、`text`、`tool_args` 或 `content_parts`；
- `enforcement`: `strict`、显式允许的 `json_object` 或 `none`；
- `streaming_safe`: 是否允许增量展示；
- `repairable`: 是否允许一次同契约修复请求。

模型统一使用 Pydantic v2：

- `ConfigDict(extra="forbid")` 拒绝未声明字段；
- `Field` 声明长度、枚举、正则和数量边界；
- `model_validator` 声明跨字段约束，例如 `order` 连续、ID 唯一；
- 通过 `model_json_schema()` 生成 Provider Schema；
- 领域语义校验仍由纯契约规则或 application mapper 执行，不放入 Provider Adapter。

首批契约：

| 角色 | 契约 |
| --- | --- |
| `diagnostic_followup` | `DiagnosticFollowupV1` |
| `syllabus_generate` | `SyllabusDraftV1` / `SyllabusUnableV1` |
| `syllabus_optimize` | `SyllabusOptimizeV1` |
| `profile_chat` | `ProfileChatReplyV1` |
| `profile_summary` | `ProfileSummaryV1` |
| `teaching_decision` | `TeachingDecisionV1` |
| `teaching_reply` | `TeachingReplyV1` |

联合结果使用显式 discriminator 或互斥模型，避免用任意字段存在性推断结果类型。

### 3.1 场景适配矩阵

输出的内容类型（`format_kind`）与 Provider 的约束强度（`enforcement`）独立配置。这样新增场景只需注册契约和映射器，不需要修改业务 Gateway 或复制解析逻辑。

| 场景 | `format_kind` | 首选 enforcement | 运行时要求 |
| --- | --- | --- | --- |
| 课纲、诊断追问、教学决策 | `structured_json` | `strict` | Provider 发送完整 JSON Schema；解析后才允许写入 Goal/Run 状态 |
| Provider 不支持 Schema 的非副作用输出 | `structured_json` | 显式 `json_object` | 仍执行同一 Pydantic 校验；契约必须声明允许降级，不能由 Adapter 自动决定 |
| 面向用户的自然语言回复 | `text` 或带元数据的 `structured_json` | `none` 或 `strict` | 纯文本可流式；带引用、状态或建议更新时使用结构化包装并在结束时校验 |
| 工具/动作参数 | `tool_args` | `strict` | 参数使用独立契约；副作用动作必须缓冲、审批、校验后才能派发 |
| 成功/无法完成等多分支结果 | `structured_json` | `strict` | 使用 discriminator 联合模型，分支必须穷举且每个分支独立版本化 |
| 多段文本、引用、附件元数据 | `content_parts` | `strict` | 每个 part 有类型和大小边界；公开流只发送已验证 part，失败发送 `aborted` |

`text` 不强行套用 JSON Schema；但只要文本结果包含会驱动业务状态的字段，就必须改用结构化契约。`tool_args` 与普通模型回复共用 Registry、schema hash、错误和修复机制，动作执行本身仍属于 Runtime/业务模块，不进入契约包。

## 4. Registry 与运行时

Registry 提供唯一入口：

```python
definition = registry.resolve(contract_ref)
validated = runtime.decode_and_validate(definition, provider_payload)
wire_format = runtime.compile_response_format(definition, capabilities)
```

`ValidatedOutput` 只包含：

- `contract_ref`；
- `schema_hash`；
- Pydantic 类型化对象；
- Provider usage 和 request ID 等元数据。

原始模型文本不进入 application，不写入日志，不作为业务状态持久化。

`ModelRequest` 增加：

- `output_contract_ref`；
- 可选的 `streaming_mode`（不能覆盖契约声明的 `enforcement` 或 `format_kind`）。

移除 `call_json_role(parse=...)` 的业务解析注入；由 Gateway 统一调用 Registry 和 runtime。Fake、Recorded、Live 三种 Gateway 共用同一验证运行时，确保测试结果与生产结构一致。

## 5. Provider 能力与降级策略

每个 Provider/模型先声明 `ProviderCapabilities`：

- `strict_json_schema`；
- `json_object`；
- `tool_call`；
- `content_parts`；
- `text`；
- `streaming_structured`；
- `max_schema_bytes`；
- 支持的 Schema 特性。

编译策略：

1. 契约策略为 `strict` 且 Provider 支持严格 JSON Schema：发送 `type=json_schema`、Schema 名称、Schema 内容和 `strict=true`。
2. Provider 只支持 `json_object` 且该契约明确允许降级：发送 `type=json_object`，响应仍必须经过 Pydantic 校验。
3. `text` 且 enforcement 为 `none`：不发送结构化约束，但仍执行长度、编码和安全边界检查；`tool_args`、`content_parts` 使用 Provider 对应能力编译，不能把工具参数当作普通文本解析。
4. Provider 不支持契约要求的格式：失败并返回 `MODEL_STRUCTURED_OUTPUT_UNSUPPORTED`。
5. 禁止在严格契约上静默退回自由文本或 Fake 结果。

DeepSeek 等 OpenAI-compatible Provider 的 `json_schema + strict` 能力必须通过能力探针或配置声明确认，不能仅根据 URL 推断。当前兼容路径可以继续使用 `json_object + Pydantic`，但必须显式标记为降级模式。

当前本地证据（2026-09-24）：配置默认 `strict_json_schema=false`、`json_object=true`、`streaming_structured=false`；已覆盖编译、拒绝不支持格式和流式能力缺失的自动化测试。尚未对真实 DeepSeek 账号执行能力探针，因此不得打开 strict JSON Schema 或结构化流式配置。

能力探针脚本为 `backend/scripts/probe_model_provider.py`。默认运行只打印探针计划，不访问网络；只有显式传入 `--execute`，并提供 `MODEL_BASE_URL`、`MODEL_NAME` 与 API Key 环境变量后才发送请求。脚本只输出状态码和能力结论，不输出密钥或模型响应原文。探针结果需人工复核后，才能更新 Provider 能力配置。

## 6. 流式与修复

- 需要业务副作用或状态写入的结构化结果必须完整缓冲、解析、校验后才进入 application。
- `streaming_safe=true` 的用户可见文本可以增量传输，但最终结果仍需完成契约校验；失败时发送 `aborted`，不得把部分结果保存为成功。
- 严格 Structured Output 默认采用非流式结构化调用；公开 SSE 只投影已验证字段。
- 契约校验失败最多进行一次同契约修复请求，并把有限的校验路径/错误码注入修复提示。
- 修复仍失败时返回 `MODEL_OUTPUT_REJECTED` 或 `MODEL_CONTRACT_MISMATCH`，由 application 映射到场景错误；不返回原始模型文本。

错误至少分为：

| 错误码 | 含义 |
| --- | --- |
| `MODEL_STRUCTURED_OUTPUT_UNSUPPORTED` | Provider 不支持要求的格式 |
| `MODEL_OUTPUT_INVALID` | 响应不是合法 JSON |
| `MODEL_OUTPUT_TRUNCATED` | 输出被截断 |
| `MODEL_CONTRACT_MISMATCH` | JSON 合法但不符合契约 |
| `MODEL_REPAIR_EXHAUSTED` | 有界修复仍失败 |

日志只记录 `contract_ref`、`schema_hash`、Provider 模式、错误路径、usage 和 request ID，不记录完整 payload、reasoning 或用户原文。

## 7. 版本与迁移

契约不可变。字段约束或语义发生不兼容变化时新增 `V2`，同时更新 Registry、Prompt Ref 和 schema hash；`schema_version` 是载荷字段，不能替代 `ContractRef`。

实施顺序：

1. 建立公共包、Registry、运行时和 Provider 能力矩阵。
2. 迁移 `diagnostic_followup`、`syllabus_generate`、`syllabus_optimize`、`profile_summary`。
3. 迁移 `profile_chat`、`teaching_decision`、`teaching_reply`。
4. 迁移 tool arguments、judge 等新增场景。
5. 删除旧 `parse_*`、角色级 `_normalize_structured` 和业务层 raw dict 入口。
6. 重新导出 OpenAPI；模型内部 Schema 不进入公开 OpenAPI，除非它本身是公开 API DTO。

## 8. 验收标准

- 每个契约有 Schema 快照、合法样例、缺失字段、extra 字段、边界长度、顺序错误和恶意字段测试。
- Provider 矩阵覆盖 strict JSON Schema、`json_object` 降级、不支持、截断、非法 JSON 和一次修复失败。
- Fake、Recorded、Live 对同一 ContractRef 返回相同的类型化结构。
- 未注册 ContractRef、错误版本或 schema hash 不匹配时 fail-closed。
- API 只接收 `ValidatedOutput` 映射后的 application DTO；模型原始响应不可穿透到 API、日志或数据库。
- 结构化输出失败不会写入 Goal、Run、Mastery 或其他权威状态。
- Goal 课纲生成失败能返回稳定错误码和可重试状态，并能从日志定位契约版本与失败路径。
