# 穹顶 · LiteLLM 阶段零 POC 验收评审

| 项目 | 内容 |
| --- | --- |
| 评审阶段 | 阶段零：LiteLLM 同步 POC |
| 设计基线 | [穹顶-LLM-Adapter 与 LiteLLM 演进设计](../specs/穹顶-LLM-Adapter与LiteLLM演进设计.md) `draft-2026-09-24-llm-adapter-litellm-0.3` |
| 实现范围 | 同步 `complete()`、Transport 元数据、结构化格式透传、usage/request id、错误映射和 Contract Runtime 验证 |
| 明确不纳入 | Provider streaming、前端 SSE、自动跨 Transport fallback、Factory 生产切换、Goal 当前路径改造、旧 Adapter 删除 |
| 评审状态 | **已通过，2026-09-24** |
| 建议结论 | **阶段零 POC 有条件通过；不批准 LiteLLM 灰度、自动 fallback 或删除旧 Adapter** |

> 用户确认原话：“阶段零 POC 有条件通过”。

## 1. 验收矩阵

| 验收项 | 证据 | 结果 |
| --- | --- | --- |
| 单次同步调用且 LiteLLM 重试关闭 | `backend/app/adapters/llm/litellm_transport.py`；`num_retries=0`；定向测试验证调用次数 | 通过 |
| `json_schema` / `json_object` 透传 | `backend/tests/test_litellm_transport.py` | 通过 |
| Provider 400、超时和未知发送状态 | `ProviderTransportError` 映射测试；失败统一保守为 `dispatch_state=unknown` | 通过 |
| 成功响应的 `attempt_id`、状态、request id 和 usage | `AttemptMeta` / `ProviderResponse` 测试 | 通过 |
| usage 缺失不伪造 | `test_missing_usage_is_not_fabricated` | 通过 |
| 非法 JSON 由 Contract Runtime 分类 | `default_runtime.decode_and_validate` 测试；不记录原文 | 通过 |
| Provider 响应结构非法 | `PROVIDER_RESPONSE_INVALID` 测试；不记录响应内容 | 通过 |
| 不改变现有 Gateway 和 Goal 路径 | Factory 未接入 LiteLLM；未修改 `openai_compatible.py` | 通过 |

## 2. 验证记录

- `uv run pytest tests/test_litellm_transport.py`：9 passed。
- `uv run ruff check`：通过。
- `uv run mypy`：337 个源文件无错误。
- `uv run lint-imports`：4 个模块边界契约保持通过。
- 后端全量 pytest：541 passed、36 skipped、3 failed。失败来自既有固定数据库测试数据重复和本地 `.env` 的机密矩阵，不涉及本 POC 文件；因此全量门禁不记为通过。

## 3. 评审边界与遗留门禁

本次只能确认 LiteLLM Transport 的同步 POC 可工作，不能推出 Provider 能力已被完整探测，也不能推出生产调用、流式投影或跨 Transport 切换安全。以下事项继续阻断灰度：

1. 完成 `streaming_mode`、终端事件、取消、断线和权威状态边界设计与测试。
2. 建立能力快照、Attempt Ledger、预算预扣和成本对账。
3. 明确 fallback policy，并禁止响应已开始或结果未知时切换 Transport。
4. 完成 staging Provider 回归、依赖许可证/漏洞/启动耗时/镜像体积门禁。
5. 灰度通过后再执行阶段四清理；旧 Adapter、旧配置和兼容分支在最终切换前继续保留。

## 4. 下一阶段

- 进入阶段一：修正 Gateway 流式边界，冻结 `streaming_mode`、终端事件、取消/断线语义和权威状态写入边界。
- 阶段一完成前，不修改 Factory 生产选择，不切换 Goal 当前路径，不删除 `openai_compatible.py`。
