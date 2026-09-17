# Contract tests (T0.2)

独立于完整业务的 OpenAPI / health / 错误体契约测试。

权威说明：[T0.2-契约测试说明](../../../docs/baseline/quality/T0.2-契约测试说明.md)

```bash
cd backend
uv sync
uv run pytest tests/contract tests/test_health.py -q
```

OpenAPI 冻结源：优先 `backend/openapi/openapi.yaml`（由玄武维护）。
