# LearningAgent Frontend

Next.js（App Router）Web 客户端：个人中心、学习目标、课堂与练习界面。

仓库级快速开始见根目录 [README.md](../README.md)；工程约束见 [AGENTS.md](./AGENTS.md)。

| 项 | 说明 |
| --- | --- |
| 运行时 | Node.js 22+ |
| 包管理 | 仅 **Yarn 4**（`packageManager` + `yarn.lock`；Corepack） |
| UI | Tailwind CSS v4 + HeroUI |
| API | 同源 `/api/backend/*` → 后端 `/api/v2/*` |

---

## 快速启动

先按根 README 启动后端，并保证 `API_INTERNAL_URL` 可访问。

```bash
corepack enable
yarn install --immutable
API_INTERNAL_URL=http://127.0.0.1:3001 yarn dev
```

浏览器：[http://127.0.0.1:3000](http://127.0.0.1:3000)

---

## 常用脚本

```bash
yarn dev          # 开发服务器
yarn build        # 生产构建
yarn start        # 启动构建产物
yarn lint
yarn typecheck
yarn test         # Vitest
yarn test:e2e:product   # Playwright（需本地服务与配置）
```

质量门禁（仓库根）：

```bash
python3 .codex/scripts/run_quality.py frontend
```

---

## 约定摘要

- 外部响应经 Zod（`src/lib/schemas`）再进入页面
- 会话 Cookie + CSRF；变更请求带 `X-CSRF-Token` 与 `Idempotency-Key`（除非显式跳过）
- 用户可见文案走 i18n（默认中文，支持中/英）
- 组件优先复用 HeroUI；索引见 [`HEROUI_AGENTS.md`](./HEROUI_AGENTS.md)
