# 流光 · MVP-5.3 需求评审

| 项目 | 内容 |
| --- | --- |
| 阶段 | 需求评审（`in_review` · 验证补齐） |
| 日期 | 2026-09-18 |
| 作者 | 流光 |
| 焦点 | **N-08** 三态交互可区分性（文案 / 可操作性 / 状态转换） |
| 输入 | [北辰-MVP-5.3-需求收集草案](../product/北辰-MVP-5.3-需求收集草案.md)、[OPEN-ITEMS · N-08](../../../baseline/architecture/OPEN-ITEMS.md)、5.2 交互要点与现网课堂实现 |
| 对照实现 | `frontend/components/classroom/classroom-page.tsx`、`message-list.tsx`；i18n `messages/zh.json` / `en.json`（`classroom.restoring` / `restoreFailed` / `messagesEmpty`） |
| 边界 | **不**改 STATUS、**不**实现代码、**不**调度其他角色 |

---

## 1. 结论

**N-08：交互侧通过（默认验现有即可）。**

现网课堂已具备 `restoring` / `restore_failed` / 真·空历史 三态的**互斥渲染**、**不同文案**与**不同可操作性**（composer 禁用策略符合 5.2 IX-B3）。与恢复失败文案不可互换、与 SSE reconnecting 文案已区分。本轮焦点是**人为注入或可复现路径下验收补洞**，以及成功重进回归不回退。

**是否建议补产品文案：否（非必须）。** 现有中英文案语义清晰，学习者不会把「正在恢复」误读成「空课堂」或「失败」。若验收中发现用户仍混淆，再按 R9 **允许**微调；当前**不**把补文案列为阻断。

对 N-05～N-07 仅给轻量交互意见（见 §5），无新增交互范围。

---

## 2. 用户目标（N-08）

重进课堂时，学习者能立刻判断：系统是在**拉回上次对话**、**拉失败需重试**，还是**权威确认尚无历史、可以开聊**；不会因「空列表」误以为丢课。成功恢复后，离开再进仍见上次 turns，不回退到假空态。

---

## 3. 三态对比表（文案 / 操作 / 预期）

对照现网实现与 5.2 设计要点（`restoring` → `restored` | `restore_failed` | `empty_history`；SSE reconnecting ≠ restoring）。

| 状态 | 判定条件（现网） | 可见文案（zh / en） | 主区 UI | Composer | 可操作 | 预期用户理解 |
| --- | --- | --- | --- | --- | --- | --- |
| **restoring** | 有 `threadId`；历史未成功；非 error；`historyQuery.isFetching` | 「正在恢复上次课堂…」 / `Restoring your last classroom…`（顶栏 status + 主区卡片；`aria-busy`） | 居中 muted 加载卡；**不**渲染消息列表 | **禁用** | 可返回目标；**无**「重试」主按钮 | 「课还在，等等」— 非空、非失败 |
| **restore_failed** | `historyQuery.isError` | 「无法恢复对话，请重试」 / `Could not restore the conversation. Please retry.`（`role="alert"`） | 红底错误卡 + **重试**（`historyQuery.refetch`） | **禁用** | 重试拉历史；可返回目标 | 「没拉回来，点重试」— 禁止当成空课堂开聊 |
| **真·空历史** | 历史 **success**；无 hydrate 消息；且无 bootstrap `opening_message` | 「开始提问或打个招呼吧。」 / `Ask a question or say hello to get started.`（`messagesEmpty`） | `MessageList` 空态卡片 | **可用** | 可发送 / 求助 | 「权威确认没聊过，可以开始」 |
| **restored**（对照，非本轮专项注入） | 历史 success；有 turns 和/或 opening | 顶栏转 SSE 状态文案（live / connecting / reconnecting），**非** restoring | 消息列表 + 滚至底 | 可用（非 turn/help pending） | 正常上课 | 重进见上次内容；**成功路径回归不回退** |

### 3.1 可区分性判定

| 对比对 | 文案可分？ | 可操作性可分？ | 结论 |
| --- | --- | --- | --- |
| restoring vs restore_failed | 是（过程 vs 失败+请重试） | 是（无重试主按钮 vs 有重试；均禁用 composer） | 可分 |
| restore_failed vs 真·空历史 | 是（无法恢复 vs 邀请开聊） | 是（禁用+重试 vs 可发送） | 可分 |
| restoring vs 真·空历史 | 是（正在恢复 vs 开始提问） | 是（禁用 vs 可用） | 可分 |
| restoring vs SSE reconnecting | 是（「正在恢复上次课堂」vs「sseReconnecting」类连线文案） | restoring 时主区被恢复卡占满；reconnecting 时历史已在 | 可分（5.2 IX-S5 已落实） |

### 3.2 状态转换（验收应覆盖）

```text
进入课堂（已有 thread）
  → restoring
      ├─ success + 有 turns/opening → restored（列表可见；composer 可用）
      ├─ success + 无 turns 且无 opening → 真·空历史（messagesEmpty；composer 可用）
      └─ error → restore_failed（alert + 重试；composer 禁用）
            └─ 重试成功 → 回到 restored 或 真·空历史
离开再进（曾成功 hydrate 且有历史）→ 不得长期停在假空 / restore_failed 冒充空
```

异常分支须覆盖：网络失败可重试、权限/未登录沿用现网 AuthGate、取消操作本轮不新增（返回目标即可离开）。

---

## 4. 是否建议补产品文案

| 建议 | 说明 |
| --- | --- |
| **本轮默认：不补** | zh/en 三键已对齐 5.2 设计方向；语义与可操作性双重区分，满足 N-08「UI 可区分」与 R9「若分不清才允许补」的前置判断。 |
| **可选微调（非阻断）** | 仅当人工走查仍混淆时：`restoreFailed` 可略加强「对话历史」字样（如「无法恢复课堂对话历史，请重试」），进一步远离空态邀请语气；**非**当前必改。 |
| **禁止方向** | 勿把空态改成「暂无消息」类中性句（易与失败空壳混淆）；勿在 restore_failed 下启用 composer。 |

---

## 5. N-05～N-07 轻量交互意见

| ID | 交互意见 | 是否改交互 |
| --- | --- | --- |
| **N-05** | 狗粮路径沿用现有画像 Chat + 课堂回合；无新状态机。签字证据表不进 UI。 | 否 |
| **N-07** | 正式构建课堂 **零** B4/`debug_context` DOM；与学习者主阅读序隔离（5.2 IX-S2）。验收补洞即可。 | 默认否；仅缺陷时修 |
| **N-06** | 主路径 E2E 至少含「重进恢复成功」；三态故障注入可与 N-08 共用脚本或手工清单，**不**要求本轮把三态全进 CI。 | 否（门禁命令级） |

---

## 6. 验收标准（交互可测）

- [ ] 人为注入或节流下可**稳定看见** restoring 文案，且 composer 不可发。
- [ ] `restore_failed`：独立错误文案 + 重试；composer 不可发；**不得**出现 `messagesEmpty`。
- [ ] 真·空历史：仅权威空（无 turns、无 opening）出现 `messagesEmpty`；composer 可发。
- [ ] 成功重进：有历史时见上次 turns（及 phase/node 一致）；**不**回退为假空或长期 restoring。
- [ ] SSE reconnecting 文案与 restoring **不同键、不同语义**。

---

## 7. 风险与待确认

| ID | 类型 | 说明 | 建议归属 |
| --- | --- | --- | --- |
| **IX-R1** | 验收风险 | restoring 在局域网常过快，5.2 UAT 已出现「未截稳」。不注入/不节流则「三态全景」仍可能只验到 restored。 | 明镜定注入方式（DevTools 慢网 / mock 延迟 / 故障桩）；流光不扩产品范围 |
| **IX-R2** | 口径 | 「真·空历史」现网还要求 **无** `opening_message`。有 opening 时列表非空（opening 气泡），不应判为空历史。验收用例须写清，避免误测。 | 北辰/明镜对齐用例表述 |
| **IX-R3** | 非阻断 | `MessageList` 在未传 `emptyLabel` 时也会 fallback `messagesEmpty`；现网空历史路径有显式传入。回归时勿去掉该分支，以免与失败态渲染顺序耦合。 | 织梦实现期注意；本轮非必改 |
| **IX-Q1** | 待确认 | 本轮 N-08 是否**强制**自动化注入三态，还是「可复现手工 + 成功重进自动化」即可？产品草案写「人为注入或可复现路径」。 | 请北辰在汇总中与明镜拍板（交互无偏好，只要可测） |

---

## 8. 交接

| 项 | 内容 |
| --- | --- |
| 完成内容 | N-08 三态交互可区分性评审；轻量意见 N-05～N-07 |
| 变更文件 | `docs/initiatives/MVP-5.3/reviews/流光-MVP-5.3-需求评审.md` |
| 验证 | 静态对照课堂页状态机 + zh/en 文案（未跑浏览器） |
| 未执行 | 浏览器注入三态实走查（属验收期） |
| 遗留风险 | IX-R1（瞬态难观测）、IX-R2（空历史含 opening 口径） |
| 下一角色 | 北辰汇总各角色评审 → **询问用户意见**；用户未明确「评审通过」前不升 `in_progress` |
| 下一步 | 汇总采纳本结论：「默认验现有；**不强制补文案**」 |
