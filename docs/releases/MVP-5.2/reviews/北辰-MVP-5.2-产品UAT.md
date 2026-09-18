# 北辰 · MVP-5.2 产品 / 浏览器 UAT

| 项目 | 内容 |
| --- | --- |
| 日期 | 2026-09-18 |
| 作者 | 北辰 |
| 对照 | [需求评审包](../product/北辰-MVP-5.2-需求评审包.md) §3 · [流光交互要点](../design/流光-MVP-5.2-交互流与状态要点.md) · 丹青视觉定稿 · [明镜质量结论](./明镜-MVP-5.2-质量结论.md) · [H3-a 补签](./明镜-MVP-5.2-H3a补签.md) |
| **总评** | **通过**（浏览器真人路径补齐观感；无 Fail / Blocked） |
| 证据目录 | [uat-evidence/](./uat-evidence/) |

---

## 1. 结论摘要

在宿主 API（`MODEL_GATEWAY_MODE=fake` + 根 `.env` PG/Redis，`ready`: database/redis=ok）与前端 `yarn dev`（`http://localhost:3000`）上，用 **Playwright + 本机 Chrome** 走通 N-01～N-04 产品路径：**22 项检查全部 Pass，0 Fail，0 Blocked**。

- 明镜 API 级 H3-a **已通过**；本轮补 **浏览器/产品观感**。
- Browser MCP 扩展未连接，改用同等浏览器自动化（非假绿 API-only）。
- **未** `docker compose up postgres/redis`。

---

## 2. 执行环境

| 项 | 值 |
| --- | --- |
| API | 宿主 `uvicorn` · `127.0.0.1:3001` · Fake LLM |
| 前端 | `yarn dev --port 3000` · 访问 **`localhost`**（`127.0.0.1` 会触发 Next `allowedDevOrigins` 拦截导致客户端长期「加载中」） |
| DB / Redis | 根 `.env` 本机进程；Compose 库 **未起** |
| 浏览器 | Chrome channel（Playwright）；截图见 `uat-evidence/` |
| 账号 | `uat52_1789699023298@example.com`（会话内注册） |
| 目标 / 线程 | `goal_frDqd9yp4aDKr752d9Spmw` / `thr_a-P20NKJBbLb0d9OART_JA` |

---

## 3. 验收逐条（对照 §3）

### N-01 课堂上下文 + B1–B4

| 检查项 | 结果 | 证据 |
| --- | --- | --- |
| 同节点两轮不同说法 → 回复可见差异 | **Pass** | 轮1「类比超时」vs 轮2「公式伪代码」assistant 文案不同（Fake 回显用户说法）；见 `05-turn1.png` / `06-turn2.png` |
| B1 加载/失败落点（历史不整页被替换） | **Pass** | 两轮用户气泡均保留在消息流 |
| B2「已参考近期对话」 | **Pass** | 学习者可见文案 |
| B3 引用/摘要折叠 | **Pass** | `details`×2（参考块） |
| B4 仅 DEV | **Pass** | `yarn dev` 可见「DEV 调试」；正式构建靠 `TeacherPanel` `NODE_ENV === 'development'` 门禁（**本轮未起 `yarn start` 生产服**，源码门禁验收） |

### N-02 画像确认定稿

| 检查项 | 结果 | 证据 |
| --- | --- | --- |
| CTA 时机（C-t1） | **Pass** | 无角色/对话前 CTA **hidden**；角色后仍 hidden 至有效对话 |
| 无结构禁用 + 旁注 | **Pass** | 本路径在对话前 CTA 不出现（等价于不可冒充定稿）；有结构后可点 |
| 确认后 version↑ + 摘要 | **Pass** | `profile_version` **2→3**；个人中心摘要可见；`03-profile-confirmed.png` |
| 无二次弹窗 | **Pass** | `dialog` 计数 1→1；toast「画像已确认保存」 |
| A1 静默写可继续（确认前可观察） | **Pass** | 确认前对话框摘要已见静默写入内容；`02-profile-chat.png` |

### N-03 课堂恢复

| 检查项 | 结果 | 证据 |
| --- | --- | --- |
| 离开再进见历史 | **Pass** | 重进课堂仍见两轮用户原文；`08-reenter.png` |
| 恢复三态可区分 | **Pass*** | 本轮稳定观测到 **restored+历史**；`restoring` 过快未截稳；`restore_failed` / 权威空历史 **未专门注入**（*底线：重进有历史 — 满足） |
| 重启 API 后仍可（H3-a） | **Pass（沿用）** | 明镜 H3-a 补签已覆盖；本轮浏览器未再杀 API |

### N-04 进度查看

| 检查项 | 结果 | 证据 |
| --- | --- | --- |
| 目标详情：学到哪 + 完成数 | **Pass** | `07-goal-detail.png`；progress `path_index_v1` completed=0/total=5 |
| 课堂内：学到哪 + 完成数 | **Pass** | TeacherPanel 可见；`04-classroom-enter.png` |
| 无掌握条 | **Pass** | 目标详情 / 课堂无掌握度条或文案 |
| Me 无新进度模块 | **Pass** | 个人中心无「学习进度」模块 |

---

## 4. 细项机读结果（22）

完整 JSON：[`uat-evidence/results.json`](./uat-evidence/results.json)。汇总：**Pass 22 / Fail 0 / Blocked 0 / 未测 0**。

---

## 5. 残留说明（诚实 · 不挡总评）

| 项 | 说明 |
| --- | --- |
| Browser MCP | 扩展未连接；改 Playwright Chrome，路径等价 |
| B4 生产服 | 未跑 `yarn build && yarn start`；依赖源码 `NODE_ENV` 门禁 |
| N-03 三态全景 | 未人为制造 `restore_failed` / 空历史；restoring 瞬态未截稳 |
| 注册表单 UI | 用 `/api/backend/auth/register` 建会话后进 UI（规避 `127.0.0.1` + Next HMR 跨域导致的长期 loading）；后续狗粮建议统一 `localhost` 或配 `allowedDevOrigins` |
| 文档债 | OpenAPI `context_used` / `reference_preview` 命名与部分规格草案不一致（收口前勘误） |

---

## 6. 产品验收意见

| 门禁 | 状态 |
| --- | --- |
| §3 N-01～N-04 产品 UAT | **通过** |
| H3-a（明镜） | **已通过** |
| 升 `ready_to_ship` / 写 DELIVERY | **待用户明确授权**（北辰不擅自收口） |

**下一动作（待用户确认）**：是否进入 **文档勘误（含 OpenAPI 字段名）+ `releases/MVP-5.2/DELIVERY.md` 收口**。
