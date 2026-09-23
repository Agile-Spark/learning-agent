"""Agent 运行时（Runtime Harness · 包名 ``runtime``，C-TD-06）。

依赖方向：
  entrypoints(agent_worker) → runtime → Agent Port（由 bootstrap 注入）
  **禁止** runtime 依赖 ``app.api`` / FastAPI / 具体 HTTP
  **禁止** runtime 硬编码 ``agents.classroom`` 图实现
"""
