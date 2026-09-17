# 03 · LLM Port 真实适配与 Fake 开关

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.1 |
| 状态 | 技术设计草案 |
| 作者 | 穹顶（实现细则联评 **灵枢**） |
| 日期 | 2026-09-17 |
| 产品决议 | 画像 Chat + 课堂必真；Judge **不强制**同批；CI 可用 Fake |

---

## 1. 目标

废弃「本地默认运行时 Fake/mock LLM」对**画像 Chat**与**课堂教学决策/回复**的依赖；密钥与模型仅 env；未配置时**失败可诊断**，禁止静默 Fake 成功。测试与 CI 显式 Fake。

---

## 2. 现状

| 组件 | 现状 |
| --- | --- |
| `ModelGateway` Port | 已有；T4.1 仅 Fake/Recorded |
| `FakeModelGateway` / `RecordedModelGateway` | 编排默认 Fake |
| 画像 | `profile_chat_v0_mock`；应用层可走 mock 文案路径 |
| 课堂 | `teaching_decision` / reply 经 Fake |
| Judge | Fake 路径；本版不强制切真 |

---

## 3. 适配器与开关

### 3.1 模式

| `MODEL_GATEWAY_MODE` | 行为 |
| --- | --- |
| `live` | 使用真实 HTTP 适配器（OpenAI 兼容优先） |
| `fake` | `FakeModelGateway`（CI/单测默认） |
| `recorded` | 可选；契约回归固件 |

> **命名对齐灵枢**：[灵枢-MVP-5.1-真实LLM接入与Mock退役规格](./灵枢-MVP-5.1-真实LLM接入与Mock退役规格.md) 使用 `live`（勿再用 `real`）。Env 权威清单以灵枢 §1.2 为准。

**推荐默认**：

| 环境 | 默认 |
| --- | --- |
| `APP_ENV=test` / CI | `fake` |
| `APP_ENV=local|development` | `live`（**若**必要密钥齐全）；缺密钥 → **懒失败**（业务调用失败：`MODEL_NOT_CONFIGURED` / `UPSTREAM_MODEL_ERROR`），**禁止**自动降 Fake |

### 3.2 Env

以灵枢规格 §1.2 为权威（`MODEL_BASE_URL` / `MODEL_API_KEY` / `MODEL_NAME*` / `MODEL_TIMEOUT_MS*` 等）。云舟写入 `.env.example` 与 Compose 对齐说明。

### 3.3 实现边界

- 新适配器：`adapters/llm/openai_compatible.py`（名称可调整）。
- **禁止**在适配器内写 Learner Store / 掌握。
- 结构化输出：沿用现有 `ModelResponse.structured` 契约；灵枢负责 prompt_ref / schema / 校验与降级模板策略。
- 超时、重试：仅幂等读；课堂写路径重试策略由灵枢+玄武对齐（建议默认不盲目重试决策调用）。
- 日志：记录 `model_policy_ref`、usage、latency、`request_id`；**禁止**完整提示词/密钥/思维链。

---

## 4. 覆盖矩阵

| 调用点 | 本版要求 | policy_ref 方向 |
| --- | --- | --- |
| 画像 Chat / regenerate（若走模型） | **真实**（mode=`live`） | 废弃默认 `profile_chat_v0_mock` 作为成功路径；可保留 mock ref 仅在 fake 模式 |
| 课堂 `teaching_decision` | **真实** | 替换 `*_fake` 默认 |
| 课堂 `teaching_reply` | **真实** | 同上 |
| Judge / assessment 长文本 | **允许 Fake** | 不强制；灵枢可给「跟进」建议 |
| ai_eval runner | 保持 Fake/录制 | CI |

---

## 5. 失败语义

| 情况 | HTTP / code |
| --- | --- |
| 未配置密钥但 mode=`live` | `503` 或 `502`；建议 `MODEL_NOT_CONFIGURED` |
| 上游 4xx/5xx | `UPSTREAM_MODEL_ERROR` |
| 超时 | `UPSTREAM_TIMEOUT` |
| 结构化校验失败 | 领域错误或降级模板（灵枢定）；**不得**写掌握通过 |

前端：错误码中英映射齐全。

---

## 6. 与编排装配

- `LangGraphClassroomOrchestrator` 构造：从 DI/`get_model_gateway()` 取实例，**禁止**硬编码 `FakeModelGateway()` 为唯一生产路径。
- `ProfileService`：经同一 Gateway Port，去掉「永远 mock 文案成功」的本地默认（fake 模式除外）。

---

## 7. 灵枢待补清单（并行）

1. 真实 prompt_ref / schema / 安全上下文分区是否变更。
2. 成本预算 role 与日限额告警（可沿占位）。
3. Judge 是否单独 initiative 跟进。
4. 画像 regenerate 异步语义与真实模型对齐。

---

## 8. 验证

- 本地 mode=`live` + 有效密钥：画像与课堂回合非固定 Fake 稿。
- 本地缺密钥：失败明确，无假绿。
- CI：`MODEL_GATEWAY_MODE=fake` 全绿。
- 单测继续注入 Fake/Recorded。
- 细节与退役清单以灵枢规格为准；本文件为架构边界与任务挂钩摘要。
