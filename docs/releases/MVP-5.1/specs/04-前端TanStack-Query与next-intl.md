# 04 · 前端：TanStack Query 迁移与 next-intl 接入

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.1 |
| 状态 | 技术设计草案 |
| 作者 | 穹顶 |
| 日期 | 2026-09-17 |
| 实现 | **织梦**；交互对齐 [流光文档](../design/流光-MVP-5.1-登录注册与语言切换交互.md)；视觉 **丹青** |

---

## 1. 目标

1. 业务 REST **全部**经 TanStack Query（Query/Mutation / queryOptions）；页面无散落业务 `fetch`。
2. 接入 **next-intl**：默认 **zh**，支持 **en**；废弃「仅中文 `copy` 单对象」为唯一权威。
3. 登录/注册完整 UI 流程（邮箱+密码）。

参考 hyperse-portal `apps/main`：**只借鉴模式**（`withNextIntl`、`getRequestConfig`、`messages/{locale}.json`、`defineRouting`），**不照抄**进仓。

---

## 2. TanStack Query 策略

### 2.1 现状

- 已有 `QueryClientProvider`、`lib/query/hooks.ts`、`options.ts`、多数业务 hooks。
- 传输层 `apiFetch` 保留；SSE 课堂事件仍直连 `fetch`（`lib/api/classroom.ts`）。
- 缺口：登录注册 Mutation；可能残留的页面级/组件级业务请求；dev login 仍为主入口。

### 2.2 规则（强制）

| 允许 | 禁止 |
| --- | --- |
| `lib/api/*` 内 `apiFetch` 被 `queryFn`/`mutationFn` 调用 | 页面/组件直接 `fetch` 业务 REST |
| SSE/stream 集中在 `lib/api/classroom`（或 `lib/sse/*`）+ hook | 把 SSE 假装成 `useQuery` 且无文档 |
| 健康检查等经 `useQuery` | 绕过 Zod 校验消费响应 |

### 2.3 迁移步骤

1. 盘点：`rg "fetch\\("` / 非 hooks 的 `apiFetch` 调用点。
2. 补 `useRegisterMutation` / `useLoginMutation`；降级 `useDevLoginMutation` UI。
3. 统一错误：`error.code` → `useTranslations('errors')`。
4. 明镜/织梦收口：无页面级业务 `fetch(`（SSE 模块例外清单写入本文件或 README）。

### 2.4 SSE 例外（文档化）

- 模块：`frontend/lib/api/classroom.ts`（`classroomEventsUrl` + stream `fetch`）及对应 hook。
- 生命周期：连接、断线重连、`Last-Event-ID`、卸载 abort——保持单一模块，不散落页面。

---

## 3. next-intl 接入约束

### 3.1 推荐路由形态（Q10）

| 项 | 推荐 |
| --- | --- |
| `locales` | `['zh', 'en']` |
| `defaultLocale` | `zh` |
| `localePrefix` | **`as-needed`**（默认中文无前缀；英文 `/en/...`） |
| 备选 | `never`（全靠 cookie/header）；若选型冲突由织梦评估 Next 版本兼容性后回写 |

产品只验收：默认可切换中文、可切英文；不强制 URL 形态。

### 3.2 目录约定（建议）

```text
frontend/
  messages/zh.json
  messages/en.json
  i18n/routing.ts
  i18n/request.ts
  proxy.ts               # next-intl locale proxy（Next.js 16；原 middleware.ts）
  app/[locale]/...       # 若 as-needed/always；若 never 则保持现结构 + provider
```

具体是否引入 `app/[locale]` 由织梦按 next-intl 与现有 App Router 结构选型；**验收不绑定目录名**。

### 3.3 文案迁移

| 阶段 | 动作 |
| --- | --- |
| 迁移期 | `lib/i18n.ts` 的 `copy` 可作临时桥，逐步搬到 messages |
| 收口 | 用户可见文案不得残留未迁移硬编码；开发态 debug 可例外 |
| 错误码 | `errors.<CODE>` 中英齐全（含本版新增 Auth/LLM 码） |

### 3.4 语言切换（Q5 推荐）

- 控件：全局壳层可见（顶栏）。
- 持久化：Cookie（next-intl 常用）或 `localStorage`；**本版不写** `/me` 资料字段。
- 刷新后保持上次选择（流光确认交互细节）。

### 3.5 依赖

- `yarn add next-intl`（Yarn v4+）；禁止 npm/pnpm。

---

## 4. 登录注册 UI（工程约束）

- 路由：`/login`、`/register`（加 locale 前缀规则）。
- 对接契约 05；成功后进入个人中心。
- 成人用户定位提示文案（产品规则；非法务结论）。
- 无 OAuth/验证码 UI。

---

## 5. 验证

- `yarn` lint / typecheck / test / build（frontend-quality hook）。
- 代码审查：无页面级业务 `fetch(`。
- 手工：默认中文 → 切英文 → 主导航/登录注册/错误提示切换。
- 可选：缺 key 检查脚本（P1）。
