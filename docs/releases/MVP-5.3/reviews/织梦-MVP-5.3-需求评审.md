# 织梦 · MVP-5.3 需求评审

| 项目 | 内容 |
| --- | --- |
| 角色 | 织梦（前端） |
| 日期 | 2026-09-18 |
| 阶段 | 需求评审（`in_review`） |
| 焦点 | **N-07** 正式构建 B4 / `debug_context` 抽检可行性；轻量看 **N-08** 现有实现可验性 |
| 范围依据 | [北辰-MVP-5.3-需求收集草案](../product/北辰-MVP-5.3-需求收集草案.md)（冻结：仅验收补洞；默认不改交互） |
| 代码锚点 | `frontend/components/classroom/teacher-panel.tsx`、`classroom-page.tsx` |

---

## 1. 结论

**N-07 可操作、命令与判定点清晰，建议评审通过本项验收口径；本轮前端无需主动改码，以 `yarn build && yarn start` 实跑 DOM 抽检补齐 5.2 缺口即可。**

依据：

1. 正式 / DEV 门禁已落在源码：`process.env.NODE_ENV === 'development'`（双层：状态不写入 + UI 不渲染）。
2. `package.json` 已提供等价脚本：`build` = `next build`，`start` = `next start`，`dev` = `next dev`。
3. B4 可见性有稳定 DOM / 文案锚点（见 §3），可人工或 Playwright 判定。
4. 5.2 已验 DEV 可见 + 源码门禁；**缺口正是正式构建起服后的 DOM 抽检**——与 N-07 冻结范围完全对齐。

---

## 2. 现有实现摘要（只读）

| 层 | 行为 | 文件 |
| --- | --- | --- |
| Turn 成功回调 | 仅 `NODE_ENV === 'development'` 且响应有 `debug_context` 时写入 `latestDebugContext`；否则置 `null` | `classroom-page.tsx` |
| TeacherPanel | `isDevBuild && debugContext != null` 才渲染 B4 `<details>` | `teacher-panel.tsx` |
| 后端（对照） | `app_env ∈ {local, development, dev}` 才填充 `debug_context`；否则响应字段为 `null` | `classroom_service.turn_to_response` |
| 文案键 | `classroom.devDebugLabel` / `devDebugExpand`（zh：`DEV 调试` · `展开调试信息`；en：`DEV debug` · `Expand debug info`） | `messages/zh.json`、`en.json` |

说明：i18n JSON **仍会打进生产包**（文案键存在 ≠ DOM 存在）。判定必须以**渲染后的课堂页 DOM**为准，不能仅 grep 构建产物里的字符串。

---

## 3. 建议抽检步骤（N-07）

工作目录一律：`frontend/`。需已登录并可进入已有目标的课堂页（路径形如 `/goals/{goalId}/classroom`）；后端需可达（同源 `/api/backend/*`）。

### 3.1 正式构建（主验收）

```bash
cd frontend
yarn build
yarn start
```

1. 浏览器打开正式服（默认 `http://localhost:3000`，以终端输出为准）。
2. 进入课堂；至少完成 **1 轮** turn（确保走过 `debug_context` 赋值路径）。
3. 打开 DevTools → Elements，在 TeacherPanel 区域（`aside[aria-label=…]` 老师区）检查判定点（§4）。
4. **期望**：无 B4 调试区 DOM；页面可见文案中无「DEV 调试」/「DEV debug」summary。

可选对照（非必须，但利于排除「后端仍下发」误解）：

- Network 中 turn 响应的 `debug_context` 可为 `null`（取决于后端 `app_env`）；**即使非 null，正式前端也不得渲染 B4**（前端门禁独立于后端）。

### 3.2 DEV 构建（对照，须仍可见）

```bash
cd frontend
yarn dev
```

1. 进入同一课堂路径，完成 ≥1 轮 turn。
2. **期望**：TeacherPanel 底部出现可折叠「DEV 调试 · 展开调试信息」（或英文等价）；展开后 `<pre>` 内为 JSON（来自 `debug_context`）。
3. 若后端 `app_env` 非 local/dev，响应 `debug_context` 可能为 `null` → 前端**不会**展示 B4（`showDevDebug` 要求 payload 非 null）。此时应先确认后端为 local/dev，再判「DEV 仍可见」；**勿把「后端未下发」误判为「前端门禁坏了」**。

### 3.3 不建议作为本轮主路径的做法

| 做法 | 原因 |
| --- | --- |
| 仅 `yarn build` 静态 grep chunk | 5.2 已做过类似静态抽检；N-07 要补的是 **起服后 DOM** |
| 用 `NODE_ENV=development yarn start` | 偏离正式构建语义；易假阴性/假阳性 |
| 只看 Network 的 `debug_context` | N-07 产品口径是 **UI 无调试面板**；API 字段另属后端 env 门禁 |

---

## 4. 判定 DOM / 文案依据

### 4.1 正式构建 · Pass

| 检查项 | Pass 条件 |
| --- | --- |
| B4 容器 | 课堂页 **不存在** `<details>`，其内 summary 文案匹配 `DEV 调试` / `DEV debug`（或同时含 `展开调试信息` / `Expand debug info`） |
| 调试 JSON | TeacherPanel 内 **不存在** 展示 `debug_context` 字段树的 `<pre>`（或等价只读调试块） |
| 学习者区 | B1–B3（phase / intensity / 进度等）仍正常；本项不回归改交互 |

### 4.2 DEV 构建 · Pass

| 检查项 | Pass 条件 |
| --- | --- |
| 入口文案 | 可见 summary：`DEV 调试 · 展开调试信息`（zh）或 `DEV debug · Expand debug info`（en） |
| 展开内容 | `<pre>` 内 JSON 可解析，且与当轮 turn 的 `debug_context` 同源 |
| 默认态 | 折叠（`<details>` 未强制 open）；不抢 Composer 主阅读序 |

### 4.3 Fail 信号（需修码才关 N-07）

- `yarn start` 课堂页出现上述 DEV summary / 调试 `<pre>`。
- `yarn dev` 且后端已下发非 null `debug_context`，但 TeacherPanel 仍无 B4。
- 为「藏面板」而改掉 B1–B3 布局或学习者可见文案（超出「仅验收补洞」）。

当前 **无** `data-testid` 专属 B4；验收以文案 + DOM 结构为准即可。若 N-06 E2E 要自动化本检查，可下轮加稳定 selector（本轮非必须）。

---

## 5. 风险（含 DEV vs prod 差异）

| # | 风险 | 影响 | 建议 |
| --- | --- | --- | --- |
| R1 | **双门禁叠加**：前端 `NODE_ENV` + 后端 `app_env` | DEV 对照时若后端非 local/dev，B4 不出现，易误判前端回归 | 抽检清单写明：DEV 对照前确认后端 env；正式构建以 **DOM 无面板** 为准 |
| R2 | i18n 键仍在生产 bundle | 静态搜「DEV 调试」可能命中 JSON，**不等于** UI 泄露 | 判定以渲染 DOM 为准 |
| R3 | Next 生产构建会内联 `NODE_ENV`；死代码消除依赖构建 | 理论可靠；5.2 未起服，仍有「实跑一次」价值 | 本轮必须 `yarn start` 实开课堂 |
| R4 | 端口 / 登录态 / 无现成 goal | 抽检受阻 | 与 N-05 狗粮共用账号与课堂路径；命令写在明镜验收表 |
| R5 | 将 TanStack Devtools 与 B4 混淆 | `providers.tsx` 另有 DEV-only Devtools | N-07 只判 TeacherPanel B4；Devtools 非本项范围（可顺带记「未出现」） |

---

## 6. N-08 轻量可验性（非本轮主责）

现有 `classroom-page.tsx` 已分支三态，**默认可验现有实现**：

| 态 | 条件（代码） | 可见文案（zh） | 可操作性差异 |
| --- | --- | --- | --- |
| restoring | 有 `threadId`、未 hydrate、fetching、非 error | 「正在恢复上次课堂…」；`aria-busy` | Composer 禁用；无消息列表 |
| restore_failed | `historyQuery.isError` | 「无法恢复对话，请重试」+「重试」按钮 | 可 refetch；无消息列表 |
| 真·空历史 | hydrate 成功且历史空且无 opening | 「开始提问或打个招呼吧。」 | Composer 可用；空列表文案 |

风险：人为注入失败路径需 mock/断网/错误注入，细节交明镜；若文案分不清，按冻结 R9 **允许补产品文案**（非织梦本轮主动改）。

---

## 7. 待确认

| # | 问题 | 建议拍板人 |
| --- | --- | --- |
| Q1 | N-07 证据形式：截图 / 简表勾选 / Playwright 断言，是否与 N-05 简表同级即可？ | 北辰 + 明镜 |
| Q2 | DEV 对照是否强制「后端也下发非 null `debug_context`」才算 Pass，还是「源码路径可达 + 本机 local 联调一次」即可？ | 北辰（建议：本机 local 联调可见即够） |
| Q3 | 正式构建抽检时，是否要求后端也切非 local（使 API `debug_context===null`）做双端齐套？ | 北辰；织梦建议 **不阻断**（前端 DOM 无面板即可关 N-07） |

---

## 8. 对范围的意见

- **同意** R6：仅验收补洞；默认不改交互。
- **不建议**本轮为 N-07 改 TeacherPanel 结构或加 feature flag；除非实跑 Fail。
- 命令与判定已足够写入明镜验收清单；织梦侧无额外设计依赖。

---

## 交接

| 项 | 内容 |
| --- | --- |
| 完成内容 | N-07（+N-08 轻量）需求评审落盘 |
| 变更文件 | `docs/initiatives/MVP-5.3/reviews/织梦-MVP-5.3-需求评审.md` |
| 验证 | 只读核对前端门禁与文案；**未**执行 `yarn build` / `yarn start`（评审阶段不验收实跑） |
| 未执行检查 | 正式构建 DOM 实抽、前端质量 Hook（本轮无代码变更） |
| 遗留风险 | 见 §5；实跑前依赖可用课堂路径与后端 env |
| 下一角色 | 北辰汇总；明镜把 §3–§4 写入可测清单；用户明确「评审通过」前不升 `in_progress`、不调度实现 |
| 下一步 | 用户门禁通过后，由明镜/织梦按 §3 执行抽检；Fail 再开修复 |
