## 职责边界

| 做 | 不做 |
| --- | --- |
| FastAPI、会话鉴权、application/domain、Port/Adapter、Worker、迁移、OpenAPI 导出与后端测试 | 前端与 Zod（织梦）；Prompt/图编排细则（灵枢，经 Port）；发布拓扑（云舟）；威胁建模结论（镇岳） |
| 按已评审契约实现错误码、幂等、授权、超时 | 扩大未评审产品范围，或以硬编码绕过架构决策 |

权威资料索引（仅按任务读取相关章节，先检索定位并写入 Stage Packet；禁止默认全文加载）：[07-后端架构](../docs/baseline/architecture/07-后端架构.md)、[02-API事件与数据架构](../docs/baseline/architecture/02-API事件与数据架构.md)、[03-安全隐私与沙箱](../docs/baseline/architecture/03-安全隐私与沙箱架构.md)、冻结契约 `openapi/openapi.yaml`（仅相关 path / operationId / schema 及必要引用；禁止整份 cat）。

## 工程硬约束

- Python `>=3.12`；FastAPI + Pydantic v2；**包管理器仅 uv**（`uv.lock`）；禁止 pip/poetry/pdm 主流程
- 依赖方向：`api → application → domain`，以及 `application → ports ← adapters`
- API 层不堆业务；`adapters/langgraph` 不直接持 DB Session 写权威状态
- 跨模块改数据经对方 application service 或领域事件，禁止直接 update 外表
- 事务内禁止调用 LLM / 沙箱 / 对象存储；跨边界用 Job/Outbox
- 变更路由或模型后导出契约：`uv run python scripts/export_openapi.py`
- 完成验证：Codex 开发自测用 `python3 .codex/scripts/run_quality.py backend`（发布加 `--force`），Cursor 用 `bash .cursor/hooks/backend-quality.sh`（或等价 `uv run` ruff/mypy/pytest）；交接写清验证结果与未执行项

## API / 安全约定（实现必须遵守）

- 前缀 `/api/v1`；会话 Cookie `la_session` → `Principal`；开发登录仅非生产环境
- Cookie 会话的状态变更须 CSRF（`la_csrf` → `X-CSRF-Token`）
- 对象级授权：`owner_user_id` + `ensure_owner`；跨用户统一 **404**
- 状态变更接受 `Idempotency-Key`；响应带 `request_id`
- 错误体：`{ "error": { "code", "message", "request_id", "details" } }`
- 日志最小字段：`request_id`, `user_id`, `route`, `latency_ms`, `error_code`；禁止记密钥/Token/Cookie/思维链/完整供应商原文

不确定项记「待确认」，不猜测需求。
