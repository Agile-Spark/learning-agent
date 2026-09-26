# 穹顶 · LiteLLM 阶段二 Transport 接入验收评审

| 项目 | 内容 |
| --- | --- |
| 评审阶段 | 阶段二：ModelTransport 抽出与 Gateway 注入集成 |
| 设计基线 | [穹顶-LLM-Adapter 与 LiteLLM 演进设计](../specs/穹顶-LLM-Adapter与LiteLLM演进设计.md) `draft-2026-09-24-llm-adapter-litellm-0.4` |
| 实现范围 | `ModelTransport` 契约、Attempt 元数据、LiteLLM/HTTPX 同步 Transport、Contract-aware Gateway、错误/usage/request id 映射、生命周期关闭 |
| 明确不纳入 | Factory 生产切换、Provider streaming、自动跨 Transport fallback、Attempt Ledger 持久化、预算预扣、LiteLLM 灰度、旧 Adapter 清理 |
| 评审状态 | **已提交，待用户确认** |
| 建议结论 | **阶段二有条件通过；LiteLLM 灰度和自动跨 Transport fallback 继续阻断** |

## 1. 验收矩阵

| 验收项 | 证据 | 结果 |
| --- | --- | --- |
| Provider-neutral Transport 契约 | `backend/app/ports/model_transport.py`：`ProviderRequest`、`ProviderResponse`、`ProviderEvent`、`AttemptMeta` | 通过 |
| Attempt 元数据由 Transport 产生 | 成功、异常、响应解析失败均携带 `attempt_id`、`dispatch_state`、model、transport、request id、usage、终态 | 通过 |
| LiteLLM 重试关闭 | `LiteLLMTransport.complete()` 固定传递 `num_retries=0` | 通过 |
| HTTPX 迁移 Transport | `backend/app/adapters/llm/httpx_transport.py`；同步、SSE 事件、错误状态和 `ConnectError → NOT_SENT` 映射 | 通过 |
| 结构化 response format 透传 | `json_schema` 与 `json_object` 测试；Gateway 统一编译 | 通过 |
| Contract Runtime 与 Provider SDK 解耦 | `TransportModelGateway` 只依赖 Transport Port；`lint-imports` 4 项契约通过 | 通过 |
| Gateway 统一校验和错误映射 | `backend/tests/test_transport_gateway.py` 覆盖校验、配置缺失、timeout、streaming unsupported | 通过 |
| usage、request id、timeout 映射 | `backend/tests/test_litellm_transport.py` 与 Gateway 集成测试 | 通过 |
| 生命周期关闭 | `TransportModelGateway.close()` 透传 Transport，Fake Transport 测试验证 | 通过 |
| Provider streaming 不被伪造 | `LiteLLMTransport.stream()` 返回 `PROVIDER_STREAMING_UNSUPPORTED` | 通过 |
| 生产路径未提前切换 | Factory 仍使用现有 Gateway；Transport 仅构造注入专项验证 | 通过 |

## 2. 验证记录

- `uv run pytest tests/test_transport_gateway.py tests/test_litellm_transport.py`：14 passed。
- `uv run pytest tests/test_httpx_transport.py tests/test_failover_transport.py`：12 passed。
- `uv run pytest tests/test_streaming_boundary.py tests/test_model_gateway_t_ai1.py tests/test_transport_gateway.py tests/test_litellm_transport.py`：37 passed。
- `uv run ruff check app tests/test_transport_gateway.py tests/test_litellm_transport.py`：通过。
- `uv run mypy app/adapters/llm app/ports/model_transport.py`：通过。
- `uv run lint-imports`：4 个模块边界契约通过。

## 3. 条件与遗留门禁

本阶段只证明 Transport 接口和注入式 Gateway 集成可工作，不证明 LiteLLM 已具备切换条件。阶段三前置实现已完成以下本地门禁，仍需完成本地 dev 真实 Provider 验证：

1. Attempt Ledger、预算预扣、实际成本对账和 provider request id 关联已落地；本地 dev 持久化查询待验证。
2. 统一 fallback policy 已落地；仅 `dispatch_state=not_sent` 且 Transport 能证明未发送时允许切换，未知结果和响应已开始时禁止重复调用。
3. Provider/model/endpoint/版本维度能力快照、过期和 fail-closed 行为已落地；真实探针快照待本地 dev 生成。
4. 补充真实 Provider 的同步回归、依赖许可证/漏洞、启动耗时、镜像体积和本地回滚证据。
5. 明确原生异步取消传播；当前同步 Transport 的取消检查由应用层事件消费边界负责。

## 4. 建议决议

```text
阶段二 Transport 接入：建议有条件通过
LiteLLM 灰度：暂不批准
自动跨 Transport fallback：暂不批准
Factory 生产切换：暂不批准
删除 openai_compatible.py：暂不批准
```

若用户确认本评审结论，下一阶段为阶段三本地切换前置门禁：能力快照、Attempt Ledger、fallback policy、成本与本地回滚验证。
