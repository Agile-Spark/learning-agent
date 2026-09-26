# 穹顶 · LiteLLM 阶段一流式边界验收评审

| 项目 | 内容 |
| --- | --- |
| 评审阶段 | 阶段一：Gateway 流式边界治理 |
| 设计基线 | [穹顶-LLM-Adapter 与 LiteLLM 演进设计](../specs/穹顶-LLM-Adapter与LiteLLM演进设计.md) `draft-2026-09-24-llm-adapter-litellm-0.5` |
| 实现范围 | `streaming_mode`、正式 Streaming Port、结构化非流式投影、SSE 终端事件、取消/失败收起语义 |
| 明确不纳入 | LiteLLM 灰度、自动跨 Transport fallback、Attempt Ledger、能力快照、旧 Adapter 清理 |
| 评审状态 | **已确认有条件通过，2026-09-24** |
| 建议结论 | **阶段一有条件通过；LiteLLM 灰度仍需完成阶段二/三门禁** |

> 用户确认原话：“阶段一有条件通过”。

## 1. 验收矩阵

| 验收项 | 证据 | 结果 |
| --- | --- | --- |
| `streaming_mode` 三态冻结 | `ModelRequest.streaming_mode`：`disabled`、`provider_stream`、`validated_projection` | 通过 |
| 非流式结构化投影 | `consume_model()` 执行 `complete → project_stream`，不调用 Provider `stream()` | 通过 |
| Provider 流式显式路由 | `StreamingModelGateway` Protocol；只在 `provider_stream` 下调用 `stream()` | 通过 |
| Gateway 不支持 Provider 流式时 fail-closed | 返回 `MODEL_STREAMING_UNSUPPORTED`，不隐式改发第二次请求 | 通过 |
| `delta` 在终端 `done` 前发送 | `iter_generation_sse()` 与阶段一测试 | 通过 |
| `done` 只在工作函数成功后发送 | `ok → snapshot → done` 事件顺序 | 通过 |
| 失败事件收起增量 | `error.partial_output_discarded` | 通过 |
| 取消事件语义 | `cancelled.partial_output_discarded`，不发送 `done` | 通过 |
| 权威状态边界 | 现有 Goal/Profile 写入位于模型返回和取消检查之后；阶段一未增加提前写入 | 通过 |
| 客户端断线不触发第二次调用 | 取消标记 + 单次路由测试；无自动重试/补调用 | 通过 |

## 2. 验证记录

- `uv run pytest tests/test_streaming_boundary.py tests/test_model_gateway_t_ai1.py tests/test_mvp55_account.py`：39 passed。
- `uv run ruff check`：通过。
- `uv run mypy`：通过；相关变更文件无类型错误。
- `uv run lint-imports`：4 个模块边界契约保持通过。
- 后端全量 pytest：547 passed、36 skipped、3 failed。失败来自既有固定数据库测试数据重复和本地 `.env` 机密矩阵，不涉及阶段一文件；全量门禁暂不记为全绿。

## 3. 遗留门禁

阶段一只冻结应用层流式边界，不能证明 LiteLLM Provider 流式能力、跨 Transport 切换或生产成本安全。进入 LiteLLM 灰度前仍必须完成：

1. 抽出并接入统一 `ModelTransport` 到 Gateway 的生产调用路径。
2. 完成能力快照、Attempt Ledger、预算预扣和成本对账。
3. 完成 fallback policy，禁止响应已开始或结果未知时切换 Transport。
4. 完成 staging Provider 回归、依赖许可证/漏洞/启动耗时/镜像体积门禁。

## 4. 下一阶段

- 进入阶段二：将 `ModelTransport` 接入 Gateway，统一 LiteLLM/HTTPX Transport 的请求、响应、生命周期和错误映射。
- 阶段二完成前，不切换 Factory 生产选择，不启用 LiteLLM 灰度，不删除 `openai_compatible.py`。
