# T4 前端旧引用核查证据

日期：2026-09-28

## 范围与结论

- 范围：`frontend/next.config.ts`、`frontend/src/lib/api`、课堂 API/SSE route、v2 routing/query 测试及前端源码/测试输入。
- 结论：N/A。排除 `node_modules`、`dist`、`.next`、`.heroui-docs` 后，未发现 `/api/v1`、`api/v1`、`v1/classroom`、`ClassroomService` 或 `classroom_service` 前端引用；无需清理或迁移。
- `frontend/next.config.ts` 仅将 `/api/backend/:path*` rewrite 到 `/api/v2/:path*`。
- `frontend/src/lib/api/client.ts` 的 SSR URL 解析仅将 `/api/backend/*` 映射到 `/api/v2/*`；课堂 REST、SSE、运行、取消、审批请求均使用 `classroom-v2`。
- SSE App Router route 的 upstream 固定为 `/api/v2/classroom/threads/{threadId}/events`。

## 验证

- 定向 Vitest：4 个文件、13 个用例通过（v2-routing、query、classroom-v2、SSE route）。
- `python3 .codex/scripts/run_quality.py frontend`：lint、typecheck、全量 Vitest（22 文件、116 用例）通过。
- 质量门禁的 `yarn build` 被运行环境阻断：Turbopack 创建子进程并绑定端口返回 `Operation not permitted (os error 1)`；日志：`.local/codex/frontend-tlmtlv5f.log`。
- 未执行 E2E；构建环境阻断后不将静态核查或单测写作构建/E2E 通过。
