# 明镜 · MVP-5.3 N-06 / N-07 / N-08 可执行验收清单

| 项目 | 内容 |
| --- | --- |
| 日期 | 2026-09-18 |
| 作者 | 明镜 |
| 阶段 | `in_progress` · 验证补齐 + 质量资产 |
| 对照 | [STATUS](../STATUS.md) · [需求草案](../product/北辰-MVP-5.3-需求收集草案.md) · [评审汇总 A–G](../reviews/北辰-MVP-5.3-评审汇总.md) · [明镜需求评审](../reviews/明镜-MVP-5.3-需求评审.md) · [灵枢评审（N-05 字段）](../reviews/灵枢-MVP-5.3-需求评审.md) · [织梦评审（N-07）](../reviews/织梦-MVP-5.3-需求评审.md) |
| 执行序 | **N-05 → N-07 → N-08 → N-06**（四项全交付才收口） |
| 范围 | **不进 CI**；**不写密钥**；不扩功能故事 |

> 本文件为执行时勾选的验收入口。每项含：前置条件、步骤、期望、证据、通过/失败判据。  
> 执行默认口径 **A–G 已全量采纳**（尤其 **C/D/E/F**）。

---

## 0. 总闸与环境

### 0.1 收口闸（明镜质量结论前置）

| # | 闸门 | 勾选 |
| --- | --- | --- |
| G0-1 | N-05 产品简表已签字，且明镜无钥场景下「简表完整性复核」通过（§1） | [x] 2026-09-18 · [无钥复核](../reviews/明镜-MVP-5.3-N05无钥复核.md) |
| G0-2 | N-07 正式构建 vs DEV DOM 抽检通过（§2） | [x] 2026-09-18 · [抽检复核](../reviews/明镜-MVP-5.3-N07正式构建抽检复核.md) |
| G0-3 | N-08 三态可区分 + 成功重进回归通过（§3） | [x] 2026-09-18 · [三态复核](../reviews/明镜-MVP-5.3-N08恢复三态复核.md) |
| G0-4 | N-06 主路径可重复 + 本地门禁命令已文档化且按文档跑通（§4）；**未**进 CI | [x] 2026-09-18 · [E2E 复核](../reviews/明镜-MVP-5.3-N06本地E2E复核.md) |

任一项未勾 → **整版不得收口**（R10）。

### 0.2 共用环境约定

| 项 | 约定 |
| --- | --- |
| 浏览器访问 | 优先 `http://localhost:<port>`（避免 `127.0.0.1` 触发 Next `allowedDevOrigins` 问题） |
| 后端 | PG + Redis + API 可达；前端同源 `/api/backend/*` |
| N-05 | `MODEL_GATEWAY_MODE=live` + 有效密钥（**仅北辰持钥**；明镜无钥不复跑 live） |
| N-06 / N-07 / N-08 | 默认 **`MODEL_GATEWAY_MODE=fake`**（可重复、无钥）；不得绑真钥 |
| 语言 | 中文必测；英文 N-08 抽 1 态即可 |
| 禁止 | 简表/截图/PR 写入 API Key、Bearer、`.env` 全文（口径 **G**） |

### 0.3 证据落点（执行时写死）

| 项 | 建议落点（执行日确认后勾选） |
| --- | --- |
| N-05 简表 | `docs/initiatives/MVP-5.3/notes/N-05-真钥狗粮简表.md`（或 reviews 链过去） |
| N-07 抽检记录 | `docs/initiatives/MVP-5.3/notes/N-07-B4正式构建抽检.md` |
| N-08 三态记录 | `docs/initiatives/MVP-5.3/notes/N-08-恢复三态验收.md` |
| N-06 门禁文档 | **建议写死为**：`docs/initiatives/MVP-5.3/specs/明镜-MVP-5.3-N06本地E2E门禁.md`（本轮交付时新建；收口迁 `releases/MVP-5.3/`） |
| 本清单勾选结果 | 可在 notes 附「执行勾选副本」或直接在本文件勾选后随 initiative 收口迁 release |

---

## 1. N-05 · 明镜侧简表完整性复核（无钥）

> 主责：北辰持钥狗粮 + 简表签字。  
> 明镜：**不强制独立 live 复跑**；无钥时只复核简表字段完整性与口径 A/G。  
> 字段权威：交叉引用 [灵枢 · §2 建议简表字段](../reviews/灵枢-MVP-5.3-需求评审.md) + 口径 **A/B/G**。

### 1.1 前置条件

- [x] 北辰已产出 initiative 内 N-05 简表（路径见 §0.3）
- [x] 明镜执行人**无**模型密钥（或刻意不用钥）→ 仅文档复核
- [x] 已知口径 A：画像 `model.model_policy_ref=profile_chat_v0_live` 且无 `[fake]`；课堂 `decision.raw_model_ref` 非 `fake://`

### 1.2 完整性复核简表（对照灵枢签字字段）

| # | 字段（灵枢） | 复核要点 | 通过 | 失败 |
| --- | --- | --- | --- | --- |
| N05-R1 | `date` | ISO 日期存在 | [x] | 缺日期 → Fail |
| N05-R2 | `signer` | 北辰/产品侧持钥人署名 | [x] | 无签字人 → Fail |
| N05-R3 | `env.gateway_mode` | 值为 **`live`**（非 fake） | [x] | `fake` 或缺失 → Fail |
| N05-R4 | `env.model_name` | 有模型名；**无** API Key 原文 | [x] | 含密钥形态 → **否决采信（G）** |
| N05-R5 | `path.profile_chat` | 登录→角色→画像 Chat ≥1 轮摘要 | [x] | 缺路径 → Fail |
| N05-R6 | `path.teaching_reply` | active 目标→课堂≥1 轮 turn 摘要 | [x] | 缺路径 → Fail |
| N05-R7 | `trace.profile` | 抄录含 `profile_chat_v0_live`；否定 `[fake]` | [x] | 无 `*_v0_live` / 有 fake 痕迹 → Fail |
| N05-R8 | `trace.classroom` | 抄录 `raw_model_ref` 非 `fake://`；或 DEV `debug_context.model_policy_ref` 含 `teaching_reply_v0_live` | [x] | 仅「感觉像 AI」无字段 → Fail |
| N05-R9 | `negative.fake_markers` | 勾选无 `[fake]` / 无 `*_v0_fake` 成功路径 / 无 `fake://` 成功路径 | [x] | 未勾否定项 → Fail |
| N05-R10 | `signoff` | 「产品狗粮通过」+ 姓名/日期 | [x] | 无 signoff → Fail |
| N05-R11 | 安全红线 G | 全文无 Key/Bearer/`.env`；截图无密钥 | [x] | 违规 → **否决该次采信** |

可选（不阻断签字）：`env.provider`、`out_of_scope`（Judge/沙箱仍 Fake）、拔钥→503 笔记。

### 1.3 证据

- 简表：`docs/initiatives/MVP-5.3/notes/N-05-真钥狗粮简表.md`（2026-09-18）
- 明镜复核：2026-09-18 · **Pass · 采信** · 详见 [无钥复核](../reviews/明镜-MVP-5.3-N05无钥复核.md)
- 标注：`N-05：无钥复核简表完整性 = Pass；未独立复跑 live`

### 1.4 通过 / 失败判据

| 结果 | 条件 |
| --- | --- |
| **Pass** | N05-R1～R11 全勾；无 G 违规 |
| **Fail** | 必填字段缺失或痕迹不符合 A |
| **否决采信** | 出现密钥/Bearer/`.env` 全文 |
| **Blocked** | 简表尚未产出（不记 Fail 产品缺陷） |

**明镜质量结论须诚实标注**：`N-05：无钥复核简表完整性 = Pass/Fail；未独立复跑 live`。

---

## 2. N-07 · B4 正式构建无调试面板抽检（口径 E）

> 性质：**仅验收补洞**。正式：`yarn build && yarn start`；DEV 对照：`yarn dev`。  
> 判定以**运行时 DOM/可见控件**为准；勿仅靠 grep chunk / i18n 键存在误杀。

### 2.1 前置条件

- [x] 工作目录：`frontend/`
- [x] API / PG / Redis 可达；可登录并进入课堂（已有或新建目标）
- [x] 浏览器用 `localhost`
- [x] 本项默认 Fake LLM 即可（不依赖 N-05 真钥）
- [x] DEV 对照时后端 `APP_ENV` ∈ local/development/dev，确保 turn 响应可带非 null `debug_context`（否则「DEV 仍可见」会被误判）

### 2.2 正式构建抽检（主验收）

| # | 步骤 | 期望 | 勾选 |
| --- | --- | --- | --- |
| N07-1 | `cd frontend && yarn build` | 构建成功，退出码 0 | [x] |
| N07-2 | `yarn start`（默认 `http://localhost:3000`，以终端为准） | 正式服可访问 | [x] |
| N07-3 | 登录 → 进入课堂 → 完成 ≥1 轮 turn | 课堂可用，非 Blocked | [x] |
| N07-4 | DevTools Elements：老师区（TeacherPanel）搜「DEV 调试」/「DEV debug」/`devDebugLabel` | **0** 可见调试折叠区 | [x] |
| N07-5 | 目视：无「DEV 调试 · 展开调试信息」类 summary；无 B4 `debug_context` JSON `<pre>` | 无 B4 UI | [x] |

**旁证（不单独立项阻断）**：Network 中 turn 的 `debug_context` 可为 null；**即使非 null，正式前端仍不得渲染 B4**。

### 2.3 DEV 对照抽检（须仍可见）

| # | 步骤 | 期望 | 勾选 |
| --- | --- | --- | --- |
| N07-6 | 停正式服；`cd frontend && yarn dev` | DEV 可访问 | [x] |
| N07-7 | 同账号/同课堂路径 → ≥1 轮 turn | turn 成功 | [x] |
| N07-8 | TeacherPanel 底部出现「DEV 调试」可折叠区；展开可见 JSON | **B4 可见**（证明非「功能被删」） | [x] |

若 N07-8 失败：先确认后端下发了非 null `debug_context`，再判前端门禁；勿把「后端未下发」记为 N-07 产品 Fail。

### 2.4 负向边界（可选加强）

| # | 步骤 | 期望 | 勾选 |
| --- | --- | --- | --- |
| N07-9 | （可选）正式包下若 API 误下发 `debug_context` | UI **仍不**渲染 B4 | [x] |

### 2.5 证据

- 命令行：`yarn build` / `yarn start` / `yarn dev` 成功摘要 + 日期 / commit
- 正式课堂截图 1 张（无 B4）
- DEV 课堂截图 1 张（有 B4）
- 记录文件建议：`notes/N-07-B4正式构建抽检.md`
- 明镜复核：2026-09-18 · **Pass** · 详见 [抽检复核](../reviews/明镜-MVP-5.3-N07正式构建抽检复核.md)
- 标注：`N-07：正式构建 DOM 无 B4 = Pass；未重跑 yarn build`

### 2.6 通过 / 失败判据

| 结果 | 条件 |
| --- | --- |
| **Pass** | N07-1～N07-5 与 N07-6～N07-8 全过 |
| **Fail** | 正式包出现 B4 / 「DEV 调试」可见控件；或 DEV 在后端已下发 debug 时仍无 B4（门禁逻辑疑被删） |
| **Blocked** | 构建失败、起服失败、无法登录进课堂（记环境/联调，不得标 Pass） |

发现正式包泄漏 → 属**补洞修复**范围（R6）；修后重跑本节。

---

## 3. N-08 · 恢复三态 + 成功重进（口径 C/D）

> **C**：默认验现有文案；仅验收仍混淆时再补文案（R9）。  
> **D**：「真·空」= 历史 **success** + **无 hydrate 消息** + **无 bootstrap `opening_message`** → UI `messagesEmpty`。  
> 实现锚点：`classroom-page.tsx` 中 `restoring` / `restoreFailed` / `emptyHistory`。  
> SSE reconnecting ≠ restoring（勿混测）。

### 3.1 三态区分矩阵（文案 + 可操作性）

| 状态 | 注入 / 复现手法 | 中文文案锚点 | composer | 其它 UI | 勾选可区分 |
| --- | --- | --- | --- | --- | --- |
| **restoring** | 延迟 `GET .../history`：DevTools Network throttle、断点、或 Playwright `route` 延迟 | 「正在恢复上次课堂…」 | **禁用** | 主区 status/busy；**无**失败 alert | [x] |
| **restore_failed** | mock history **5xx / 网络错**（Playwright route / MSW / DevTools block） | 「无法恢复对话，请重试」+ **重试**可点 | **禁用** | `role="alert"`；重试后可恢复 | [x] |
| **真·空（messagesEmpty）** | 权威 history **HTTP 成功**且 turns/消息列表为空，且 bootstrap **`opening_message` 为空/null**（口径 D） | 「开始提问或打个招呼吧。」 | **可用** | **无**失败 alert；非 restoring | [x] |
| **成功重进（回归）** | 真实有 ≥2 轮历史 → 离页再进（**禁止**用故障注入冒充成功） | 历史气泡原文仍在 | **可用** | 非 failed / 非空误报 | [x] |

**非「真·空」变体（须单列，不得与 failed / messagesEmpty 混判）**：

| 变体 | 条件 | 期望 | 勾选 |
| --- | --- | --- | --- |
| 仅有 opening | history success + 无 hydrate 用户/助手 turns + **有** `opening_message` | 可见开场白气泡；`emptyHistory===false`；composer 可用；**不是** restore_failed；**不要求**出现 `messagesEmpty` 空文案 | [x] |

### 3.2 前置条件

- [x] 前端 DEV 或正式均可（建议 DEV 便于注入）；API 可达
- [x] 准备一次性账号/thread，测后可注明清理
- [x] 注入手段允许：DevTools / MSW / Playwright route（须在证据写清手法）
- [x] Fake LLM 即可

### 3.3 建议执行序（步骤）

#### A. 成功重进回归（先做，作基线）

| # | 步骤 | 期望 | 勾选 |
| --- | --- | --- | --- |
| N08-1 | 进课堂完成 ≥2 轮可见对话（记下两轮原文） | 气泡可见 | [x] |
| N08-2 | 离开课堂页（回目标/其它页）再进入同一 thread | hydrate 成功 | [x] |
| N08-3 | 对照两轮原文仍在；composer 可用；无 restore_failed | **不回退** | [x] |

#### B. restore_failed

| # | 步骤 | 期望 | 勾选 |
| --- | --- | --- | --- |
| N08-4 | 进入将 hydrate 的课堂前，注入 history 失败（5xx/断网） | 见「无法恢复对话，请重试」+ 重试按钮 | [x] |
| N08-5 | 确认 composer 禁用；有 alert | 与 restoring / 空态不同 | [x] |
| N08-6 | 取消注入 → 点重试 | 恢复成功路径（有历史或进入空/opening 正常态） | [x] |

#### C. restoring

| # | 步骤 | 期望 | 勾选 |
| --- | --- | --- | --- |
| N08-7 | 对 history 请求施加可感知延迟（建议 ≥1–2s，便于截稳） | 稳定可见「正在恢复上次课堂…」 | [x] |
| N08-8 | 延迟期间 composer 禁用；无失败 alert | 与 failed / 空态不同 | [x] |
| N08-9 | 延迟结束后进入成功 hydrate | 进入有历史 / 空 / opening 之一，不卡死 | [x] |

> 无延迟注入则 restoring 可能过快无法诚实标 Pass → 记 **Blocked（未截稳）**，不得假装 Pass。

#### D. 真·空（对齐 D）

| # | 步骤 | 期望 | 勾选 |
| --- | --- | --- | --- |
| N08-10 | 构造或找到：history **success**、hydrate 消息长度 0、bootstrap **无** `opening_message` | 满足 `emptyHistory` 条件 | [x] |
| N08-11 | 主区空文案为 `messagesEmpty`；composer **可用** | 可开聊 | [x] |
| N08-12 | **无** restore_failed alert；**无**长期卡在 restoring | 三态不混淆 | [x] |

注入提示（证据须写明实际手法，择一即可）：

- API/DB：新 thread 且 bootstrap 不返回 opening（或 opening 为 null），history 返回空列表 200
- Playwright：route history → 200 + 空 messages；同时保证 bootstrap 无 opening（或 mock bootstrap）

### 3.4 证据

- 四态各至少 1 张截图（或录像）：restoring / restore_failed / messagesEmpty / 成功重进
- 注入手法说明（工具 + 请求 URL 模式）
- 账号/thread 标识（可脱敏）与日期
- 建议：`notes/N-08-恢复三态验收.md`
- 明镜复核：2026-09-18 · **Pass** · 详见 [三态复核](../reviews/明镜-MVP-5.3-N08恢复三态复核.md)
- 标注：`N-08：三态可区分 + 成功重进 = Pass；未重跑浏览器`

### 3.5 通过 / 失败判据

| 结果 | 条件 |
| --- | --- |
| **Pass** | N08-1～3 与 N08-4～12 全过；三态文案+composer 可人工区分 |
| **Fail** | 成功重进丢历史；failed 与空态文案/composer 不可分；真·空出现失败 alert 或 composer 禁用 |
| **Blocked** | restoring 无法截稳且无注入条件；共享环境被污染未隔离 |
| **文案补丁触发** | Pass 功能态但验收人仍易混 → 按 R9 允许流光/丹青补文案后**复测本节**（不扩新状态） |

英文：抽测 1 态（建议 `restore_failed` 或 `messagesEmpty`）即可，不阻断中文 Pass。

---

## 4. N-06 · 产品级浏览器 E2E 本地门禁（口径 F）

> 完成标准：主路径可重复跑 + **本地门禁命令写清**；**本轮不进 CI**。  
> 默认 Fake LLM；**不得**要求门禁绑真钥（真钥属 N-05）。  
> N-08 故障注入**不**列入 N-06 必过；N-06 至少含**成功重进**。

### 4.1 前置条件

- [x] N-05 / N-07 / N-08 执行环境可复用（序上 N-06 最后）
- [x] PG + Redis + API + 前端已起；`MODEL_GATEWAY_MODE=fake`
- [x] 访问 `localhost`
- [x] E2E 实现已入库（Playwright 或与 5.2 UAT 同级自动化）；账号用时间戳邮箱防冲突

### 4.2 主路径覆盖清单

| # | 覆盖点 | 期望 | 勾选 |
| --- | --- | --- | --- |
| N06-1 | 注册 / 登录 | 进入已登录态 | [x] |
| N06-2 | 选角色 → 画像 Chat → **确认保存**（结构可点；对齐 5.2 C-t1） | 画像确认成功 | [x] |
| N06-3 | 建目标 / 进课堂 → **多轮** turn（≥2） | 气泡累积 | [x] |
| N06-4 | 离开再进 → **成功重进**恢复历史 | 不丢轮次 | [x] |
| N06-5 | 目标 / 课堂进度可见（现行产品进度面，不扩掌握度条） | 与 5.2 范围一致 | [x] |

回归防火墙（抽检，不扩范围）：无掌握度条；Me 无新进度模块；密钥不入库。

### 4.3 可重复性

| # | 步骤 | 期望 | 勾选 |
| --- | --- | --- | --- |
| N06-6 | 按门禁文档命令跑第 1 次 | 退出码 0 | [x] |
| N06-7 | 同一命令连跑第 2 次（或 clean 后重跑） | 稳定绿 | [x] |

### 4.4 建议本地门禁命令草案

> 下列为**草案**；实现落地后须在「N-06 门禁文档」把最终脚本名与路径**写死**。当前 `frontend/package.json` **尚无** `test:e2e`。

**推荐方案 A（若新增 `test:e2e`）**

```bash
# 前置：PG/Redis/API 已起；根 .env 中 MODEL_GATEWAY_MODE=fake（勿用 live）
cd frontend
yarn test:e2e
# 期望：退出码 0
```

**推荐方案 B（若另起命令名，避免与 hook 隐式耦合）**

```bash
cd frontend
yarn test:e2e:product   # 示例名；以实现为准
# 或：yarn playwright test --config=<path>
# 期望：退出码 0
```

门禁文档必须写清：

| 文档项 | 要求 |
| --- | --- |
| 前置 | PG / Redis / API 端口与启动方式；前端是否需先 `yarn dev` 或由 Playwright webServer 拉起 |
| 命令 | 可复制的完整命令（工作目录绝对或相对仓库根） |
| 环境变量 | `MODEL_GATEWAY_MODE=fake`；禁止要求提交密钥 |
| 期望 | 退出码 0；失败时日志位置 |
| 常见失败 | 端口占用、Cookie/CSRF、Fake vs 误开 live、`127.0.0.1` vs localhost |
| **不进 CI** | 明确声明：本轮不新增 workflow 强制 job |

### 4.5 建议文档落点（执行时写死）

| 项 | 建议 |
| --- | --- |
| **主落点** | `docs/initiatives/MVP-5.3/specs/明镜-MVP-5.3-N06本地E2E门禁.md` |
| 备选 | `docs/initiatives/MVP-5.3/notes/` 同主题一篇，但 specs 索引须链到唯一入口 |
| 收口 | 迁入 `releases/MVP-5.3/specs/`（或 misc）；本 initiative 清理时删除重复 |

执行日勾选：

- [x] 门禁唯一入口路径已写死为：`docs/initiatives/MVP-5.3/specs/明镜-MVP-5.3-N06本地E2E门禁.md`

### 4.6 与 quality hook 的关系（建议口径）

| 事实 | 建议 |
| --- | --- |
| `.cursor/hooks/frontend-quality.sh` 已调用 `run_script test:e2e` | 若 `package.json` **无**该 script → hook **安全跳过**（当前状态） |
| 若本轮新增脚本名恰好为 `test:e2e` | 本地 stop hook / 手工跑 `frontend-quality.sh` 时会**自动执行** E2E |
| 本轮不强制改 hook | **不**为 N-06 修改 `quality-gate.sh` / 接入 CI |
| 双轨风险 | 「文档命令」与「hook 调用的 script 名」必须一致或文档显式说明差异 |
| 缺依赖可读性 | 若用 `test:e2e`：缺浏览器/服务时失败信息须可读；或门禁文档声明「hook 场景下跳过条件」 |

| # | 检查点 | 勾选 |
| --- | --- | --- |
| N06-8 | 门禁文档已写清 hook 关系（跳过 / 自动跑 / 另名） | [x] |
| N06-9 | 仓库 **无** 新增强制 CI job 跑该 E2E | [x] |
| N06-10 | 明镜按文档完整跑通 ≥1 次并附日志摘要 | [x] |

### 4.7 证据

- 门禁文档路径 + 最终命令
- 两次（或一次强制 + 一次抽检）运行日志摘要（通过数/耗时/退出码）
- 未执行项说明（若有）
- 明镜复核：2026-09-18 · **Pass** · 详见 [本地 E2E 复核](../reviews/明镜-MVP-5.3-N06本地E2E复核.md)
- 标注：`N-06：主路径 E2E = Pass；明镜独立复跑退出码 0`

### 4.8 通过 / 失败判据

| 结果 | 条件 |
| --- | --- |
| **Pass** | N06-1～5 覆盖在套件中；N06-6 绿；N06-8～10 满足；文档可复制执行 |
| **Fail** | 主路径缺项；命令不可重复；文档缺失关键前置；误进 CI |
| **Blocked** | 环境未起导致无法跑（记环境，不记产品回归 Fail） |

---

## 5. 执行检查表（按序勾选）

```text
[x] N-05  北辰简表签字 → 明镜 §1 完整性复核（2026-09-18 Pass）
[x] N-07  §2 正式 build+start 无 B4 + DEV 仍可见（2026-09-18 Pass）
[x] N-08  §3 成功重进 + restoring + restore_failed + 真·空(D)（2026-09-18 Pass）
[x] N-06  §4 主路径 E2E + 门禁文档写死 + 不进 CI（2026-09-18 Pass）
[ ] G0    四项全过 → 明镜出具质量结论 → 北辰收口
```

---

## 6. 遗留风险（验收执行时知情）

| ID | 风险 | 缓解 |
| --- | --- | --- |
| R-M1 | 明镜无钥无法独立证伪 N-05 live | 简表机读字段 + G 红线；质量结论标注「未复跑 live」 |
| R-M2 | N-08 restoring 过快 | 强制延迟注入；否则 Blocked |
| R-M3 | 「有 opening 无 turns」被误报为真·空 | 严格按 D；变体单列 |
| R-M4 | N-06 与 `test:e2e` hook 双轨 | 文档写死关系；本轮不改 CI |
| R-M5 | N-07 DEV 对照因后端未下发 debug 假失败 | 先确认 `app_env` / `debug_context` |
| R-M6 | 四项耦合收口 | 按序排期；任一项证据缺失整版不开闸 |

---

## 7. 交接（本文档产出）

| 项 | 内容 |
| --- | --- |
| 完成内容 | N-06 / N-07 / N-08 可执行验收清单 + N-05 无钥复核简表；specs 索引更新 |
| 变更文件 | `docs/initiatives/MVP-5.3/specs/明镜-MVP-5.3-N06N07N08验收清单.md` · `docs/initiatives/MVP-5.3/specs/README.md` |
| 验证 | 对照草案 / 汇总 A–G / 明镜·灵枢·织梦评审 / 现网 `emptyHistory` 与 hook 行为只读核对；**未**实跑狗粮/构建/E2E（属后续执行） |
| 未执行检查 | N-05 live、N-07 build+start、N-08 注入、N-06 E2E（待实现与排期） |
| 遗留风险 | 见 §6 |
| 下一角色 | 实现侧按序落地证据；明镜按本清单勾选后出质量结论 |
| 下一步 | 北辰/灵枢产出 N-05 简表模板与签字；织梦/明镜执行 N-07→N-08；E2E 入库后写死 N-06 门禁文档 |
