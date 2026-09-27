# Frontend Agent 指南

本文件只约定 **`frontend/` 的领域边界与工程约束**。  
代码检索、命令执行和浏览器联调使用当前会话可用工具；角色调度遵守 `.codex/TEAM.md`。

默认实现角色：**织梦**。改行为前读产品/交互/UI 与 API 契约；需求或设计决策变化须暂停并回写文档。启动与脚本以 `package.json` 为准。

## 职责边界

**做**

- Next.js 页面与组件、Jotai UI 状态、TanStack Query、Zod 校验、同源 API 客户端、i18n 文案、前端单测/关键路径 E2E
- 按契约对接错误码与会话 Cookie；覆盖加载/空/错/权限/超时/成功/响应式

**不做**

- FastAPI/迁移/权威授权（玄武）；Prompt/掌握算法（灵枢）；视觉规范拍板（丹青）；交互流程拍板（流光）；发布拓扑（云舟）
- 浏览器存模型密钥；前端发明掌握判定或权威业务状态；未评审范围硬编码「先做着」

权威资料索引（仅按任务读取相关章节，先检索定位并写入 Stage Packet；禁止默认全文加载）：[06-前端架构](../docs/baseline/architecture/06-前端架构.md)、[02-API事件与数据架构](../docs/baseline/architecture/02-API事件与数据架构.md)、交互 5.0、冻结契约 `backend/openapi/openapi.yaml`（仅相关 path / operationId / schema 及必要引用；禁止整份 cat）。

## 工程硬约束

- TypeScript；Next.js App Router；Tailwind CSS v4 + HeroUI；Jotai；Zod；TanStack Query
- 实现前端页面或交互时优先使用项目已有的 HeroUI 组件；先定位 `HEROUI_AGENTS.md` 中相关组件的文档路径，再按需阅读 `frontend/.heroui-docs/react/` 下对应文档与示例，确认 API 后开发，避免重复实现已有组件
- `HEROUI_AGENTS.md` 是索引，禁止整文件反复读取或整份注入上下文；同一修订已读过的索引和组件文档不再重读，任务变化时仅补充相关条目
- **包管理器仅 Yarn v4+**（`packageManager` + `yarn.lock`）；禁止 npm/pnpm/bun 与对应锁文件
- 业务代码在 `src/`：按功能拆分 `src/app/`、`src/views/`、`src/components/`、`src/lib/api`、`src/lib/schemas`、`src/lib/query`；避免巨型 page。和服务交互的组件放 `src/views/<kebab-case>/`，纯 UI 封装放 `src/components/<kebab-case>/`。组件文件用大驼峰，目录用 `index.ts` 导出。引用用 `@/`（指向 `src/`），不用相对路径。聊天组件在 `src/components/<package>/`，引用 `@/components/<package>`
- 外部响应必须经 Zod（`lib/schemas`）再进入页面；禁止把未校验 JSON 当可信类型
- 权威业务状态来自服务端；Jotai 仅 UI/瞬时；禁止把掌握等权威数据只放 localStorage
- 用户可见文案走 `lib/i18n`（或后续 i18n 模块），禁止散落硬编码（开发态信息可例外）
- 完成验证：从仓库根目录运行 `python3 .codex/scripts/run_quality.py frontend`（合并/发布加 `--force`）；交接写清结果与未执行项
- 必须配置 i18n 文案，禁止散落硬编码，默认语言为中文，默认支持中文和英文两种语言

## API / 会话约定（实现必须遵守）

- 浏览器走同源 `/api/backend/*`（rewrite → FastAPI `/api/v2/*`）；SSR prefetch 可用 `API_INTERNAL_URL`，统一经 `lib/api` 封装
- `credentials: 'include'`；变更请求附 `X-CSRF-Token`（读 `la_csrf`）与 `Idempotency-Key`（除非显式跳过）
- 统一解析错误体 `error.code` → 用户文案；对象级越权按后端约定表现为 404/未登录态，前端不做「假装有权」
- 导航：顶栏仅个人中心 / 学习目标 / 练习记录；课堂与 Playground **不**进主导航
- 可访问性底线：键盘可达、弹窗焦点、对比度与触控目标，遵循 HeroUI/React Aria 能力并满足 WCAG AA
- 前端不持供应商密钥；仅允许非敏感 `NEXT_PUBLIC_*`

不确定项记「待确认」，不猜测需求。

<!-- BEGIN:nextjs-agent-rules -->

# This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->
