# 流光 · RELEASE-1.0 阶段② · IX-C* 编码前冻结声明

| 项目 | 内容 |
| --- | --- |
| 版本 | RELEASE-1.0 |
| 作者 | 流光 |
| 日期 | 2026-09-23 |
| 文档性质 | **阶段②编码前冻结**（过程件 · `initiatives/.../design/`） |
| 依据 | [交互技术设计（阶段①·M8 已回写）](./流光-RELEASE-1.0-交互技术设计.md)；[跨文档一致性契约补丁 · M8](../specs/穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)；[流光技术方案评审](../reviews/流光-RELEASE-1.0-技术方案评审.md)；穹顶评审 **C-TD-04**／**C-TD-07** |
| 门禁 | Q-02＝**A**（先闭合阶段②）；本稿关闭后 **≠** 自动编码准入，须北辰汇总并由**用户**确认编码准入 |
| 边界 | **不写代码**；**不**扩大审批产品化／完整审批面板／对话内运行入口（§3.6／§21.2④） |

> **效力：** 本文钉死 IX-C1～C4 终稿、R7～R8 与 T05-A／限制帮助／T05-B 文案语义锚、IX-A6 三断言验收句。织梦实现须逐行对照；明镜用例化须引用本文行 ID。机制与 [契约补丁 M8](../specs/穹顶-RELEASE-1.0-跨文档一致性契约补丁.md) 冲突时 **以补丁为准** 并暂停实现回写。

---

## 0. 冻结清单与已拍板选项

| ID | 冻结内容 | 状态 |
| --- | --- | --- |
| **IX-C1** | 状态 × Composer／求助／停止矩阵（含 M8 行）+ 语义锚 | **冻结** |
| **IX-C2** | 先停再求助单路径终稿 | **冻结** |
| **IX-C3** | Teaching Panel 只读投影终稿要点 | **冻结** |
| **IX-C4** | 最小阻塞 UX + 占用释放才恢复（三断言） | **冻结** |
| **R7～R8** | T05-A／限制帮助／T05-B 文案语义锚 | **冻结** |
| **C-TD-04** | 交互设计文首直链补丁；去掉「若尚未落盘」 | **已执行**（见交互设计文首） |

### 阶段①开放项拍板（本稿一次性闭合）

| # | 原开放项 | 终稿裁定 |
| --- | --- | --- |
| 1 | 「停止并求助」合并 vs 两步 | **合并主按钮**「停止并求助」；辅以 Ghost「取消」回到原态。禁止三重对话框 |
| 2 | cancelled 后自动发 vs 再点 | **确认停止并求助后，cancelled 自动发** `request_help`（用户半途放弃则不发） |
| 3 | 关页续跑首次说明 | **是**：首次关页／离开前一次性轻提示（可本地已读标记）；不阻断离开 |
| 4 | 活动草稿落点 | **单权威**：底栏流式／Composer 草稿区为主投影；顶栏 Pill 只镜像「仍在生成」态，**禁止**第二套草稿 Store |
| 5 | T05 notice 落点 | **对话内 notice（主）+ 可选顶栏 Pill（辅）**；Panel 只读同步缺可选，不抢主阅读；**禁止**仅 toast |
| 6 | `restore_failed` vs 教学状态不可得 | **分栏文案**（见 §R7／矩阵行）；禁止混测成同一句 |
| 7 | 正常业务是否出现 `waiting_approval` | **产品应避免意外进入**；无论是否出现，**IX-C4 防护性最小阻塞保留**；完整面板继续 **Out** |

---

## 1. IX-C1 · 状态 × Composer／求助／停止矩阵终稿

### 1.1 可发权威（M8 · 不变量）

| 规则 | 口径 |
| --- | --- |
| `can_send`／求助可发 | 仅当 Session Store **无** active Run／active slot 占用 |
| `approval.resolved` | **只**更新审批子态／原因句／Pill；**不**单独解锁 |
| 前端 | **禁止**本地乐观解锁；以 snapshot／Store 重算 |

验收：`AC-M8-01`～`03`；交互可观测：**IX-A6**（§4）。

### 1.2 矩阵终稿

图例：✓＝可用｜✗＝禁用｜—＝隐藏｜→引导＝点按后进入 IX-C2 引导（不直接发求助）

| 行 ID | 状态／子态 | 用户一句话 | Composer 发送 | 求助 | 停止 | Pill／原因语义锚（中） | Semantic anchor (EN) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S-00 | 真·空（无历史、无 active） | 可以开聊 | ✓ | ✓ | — | （无运行态 Pill） | — |
| S-01 | restoring | 正在恢复课堂 | ✗ | ✗ | —／✗ | 正在恢复 | Restoring session |
| S-02 | restore_failed | 课堂状态恢复失败 | 按契约：可退出／重试恢复 | ✗ 成功教学路径 | — | 无法恢复课堂状态 | Couldn’t restore classroom state |
| S-03 | queued | 已排队，还没开始讲 | ✗ | →引导 | ✓ | 排队中 | Queued |
| S-04 | running | 正在生成回答 | ✗ | →引导 | ✓ | 仍在生成 | Still generating |
| S-05 | waiting_tool | 在等工具结果 | ✗ | →引导 | ✓ | 等待工具 | Waiting on a tool |
| S-06 | waiting_approval | 在等授权，不能发新消息 | ✗＋原因 | ✗ | ✓ 或拒绝／取消等价出口 | 等待授权 | Waiting for approval |
| **S-07** | **approval.resolved(approve) + Run 仍 active**（queued／running／waiting_*） | 授权过了，但回答还在跑 | **✗** | **✗** | 按 active（✓／停止中） | 仍在生成（**禁止**「已可发送」） | Still generating (**not** unlocked by approval) |
| **S-08** | **approval.resolved(reject｜expire｜cancel) + 仍 active／cancel_requested** | 授权已结束，占用未释放 | **✗** | **✗** | 停止中或按 active | 停止中／收尾中（过期≠已授权） | Stopping / wrapping up (expired ≠ approved) |
| **S-09** | **占用已释放／终态可发** | 可以继续说话 | ✓ | ✓ | — | （清除占用 Pill） | Ready to send |
| S-10 | cancel_requested | 正在停止 | ✗ | **✗**（禁止提前放开） | 「停止中」 | 停止中 | Stopping |
| S-11 | cancelled | 已停止本轮回答 | ✓ | ✓ | — | 已停止 | Stopped |
| S-12 | failed（含 **T05-A**） | 这轮失败，没有讲完 | 按 `retry_mode`（见 R7） | 不进成功教学路径 | — | 见 R7 语义锚 | See R7 |
| S-13 | succeeded + **T05-B** | 讲完了，但少了可选上下文 | ✓（无 active） | ✓ | — | 见 R8 | See R8 |
| S-14 | succeeded + **限制帮助**（limited） | 给了一般帮助；原任务没完成 | ✓（无 active；勿走 A 整课失败集） | ✓ | — | 见限制帮助锚 | See limited-help |
| S-15 | recovering（transient） | 还在恢复依据，先等等 | ✗ | ✗ | 按契约 | 恢复中 | Recovering |
| S-16 | reconnecting（仅 SSE） | 连接重连中；任务权威不变 | 按 Run 权威重算（≠取消） | 同左 | 同 Run | 重新连接 | Reconnecting |
| S-17 | 重进 + 仍有 active | 离开后回来，还在生成 | ✗ | →引导 | ✓ | 仍在生成 | Still generating |
| S-18 | §21.2④ 无对话内运行 | 课堂里不能跑代码 | —（无运行主 CTA） | — | — | 去 Playground（链接触达） | Open Playground |

> **硬禁合并：** 禁止把 S-07／S-08 与 S-09 合成一行「审批结束即可发」。`AC-M8-03` 要求矩阵显式保留上述三行。

### 1.3 Composer／停止控件文案（终稿级 · 中英各一句）

| 控件 | 中文 | English |
| --- | --- | --- |
| 停止（主 CTA） | 停止 | Stop |
| 停止中 | 停止中… | Stopping… |
| 发送禁用（active） | 回答进行中，暂时不能发送 | A reply is in progress |
| 发送禁用（审批） | 等待授权完成前不能发新消息 | Can’t send until approval finishes |
| 求助禁用→引导 | 请先停止当前回答再求助 | Stop the current reply before asking for help |
| 关页轻提示（一次性） | 离开页面不会停止回答 | Leaving won’t stop the reply |

---

## 2. IX-C2 · 先停再求助单路径终稿

### 2.1 唯一路径

```text
用户点「求助」且存在 active Run
  → 一次说明层（非三重弹窗）
       主按钮：「停止并求助」
       次按钮：「取消」→ 关闭说明；若尚未 cancel 成功则回到原 running
  → 用户点「停止并求助」
       → 发 cancel；进入 cancel_requested（求助仍禁用）
       → 到达 cancelled → **自动**发 request_help
  → 竞态：完成抢在取消前
       → 二次选择（必须显式，禁止沉默吞掉）：
            「回答已完成，是否仍要求助？」
            主：仍要求助 → 发 request_help
            次：不用了 → 关闭，终态可发
```

### 2.2 禁止句

| 禁止 | 理由 |
| --- | --- |
| `cancel_requested` 即放开求助 | 易撞 `RUN_IN_FLIGHT` |
| 双 Run 并行（讲解＋求助） | §21.2③ |
| 停止确认与求助确认叠三层 | 密度／可完成性 |

### 2.3 文案语义锚

| 场景 | 中文 | English |
| --- | --- | --- |
| 引导说明 | 要先停止当前回答，才能求助 | Stop the current reply before requesting help |
| 主按钮 | 停止并求助 | Stop and ask for help |
| 竞态二次 | 回答已完成，是否仍要求助？ | Reply finished — still need help? |
| 求助已写入、讲解失败 | 求助已生效，讲解未完成，可重试 | Help was recorded; the explanation didn’t finish — retry |

可观测：`IX-A4`／`IX-A5`。

---

## 3. IX-C3 · Teaching Panel 只读投影终稿要点

| # | 规则 | 否定句（验收用） |
| --- | --- | --- |
| P1 | Panel＝教学投影只读；权威＝确认课纲＋节点课稿＋ Dial | **无**「跳节／改下一课／重排路径」确认操作（§21.2⑤） |
| P2 | Panel 正交于 `run.status`：Run 忙不改写课纲树 | 禁止用运行态冒充进度跃迁 |
| P3 | **T05-A** | **禁止**伪造成功节点完成／掌握／结课 |
| P4 | **T05-B** | 节点仍来自确认课稿；**禁止**掌握完成／结课庆祝 |
| P5 | **限制帮助** | **禁止**因本轮宣称「解释该次执行」或任务／掌握完成 |
| P6 | 求助已生效、讲解失败 | Dial／进度与 Conversation「讲解未完成」同口径 |
| P7 | 缺 optional（B） | 可只读旁注「缺可选上下文」；**不**抢 Conversation 主 notice |

密度对齐 [DESIGN.md](../../../baseline/interaction/DESIGN.md)：扁平、紧凑；不以卡片堆叠冒充新系统。

---

## 4. IX-C4 · 最小阻塞 UX + 占用释放才恢复

### 4.1 最小阻塞（完整面板 Out）

一旦 Store＝`waiting_approval`：

1. Composer **发送禁用** + 原因句（见 S-06）。
2. **求助同步禁用**。
3. **至少一种可测出口**：停止当前 Run，和／或拒绝／取消等待（控件可简，**不可无出口卡死**）。
4. **不做**完整参数 hash／代码快照审批面板；**不做**对话内执行入口。
5. 过期文案 **不得**暗示已授权。

### 4.2 恢复条件＝占用释放（非 resolve）

**禁止**单线 `approval.resolved → Composer 恢复`。可操作性始终按 active Run／slot **重算**。

### 4.3 IX-A6 三断言（验收句终稿）

| 断言 | 可观测句 | 对应用例 |
| --- | --- | --- |
| **①** | `approval.resolved(approve)` 后若 Run 仍 active（queued／running／waiting_*），Composer 发送与求助均为 **禁用** | `AC-M8-02`；S-07 |
| **②** | `reject`／`expire`／`cancel` 后，在 active slot **释放前**，发送与求助均为 **禁用** | S-08 |
| **③** | 仅当占用已释放（无 active Run／slot）后，发送与求助 **恢复可用**，且无幽灵禁用／无出口卡死 | S-09；`AC-M8-01` |

补充否决：前端仅监听 `approval.resolved`（或 decision 成功）乐观解锁 → **交互否决**。

---

## 5. R7～R8 · T05-A／限制帮助／T05-B 文案语义锚

> R9 字段终名由穹顶＋灵枢冻结；交互侧只消费结构化 `outcome_class`／等价。下表为**终稿级语义锚**（中英各一句）；按钮 label 可与织梦对拍微调用词，**不得**改写语义类别。

### 5.1 R7 · T05-A（明确失败）

| 维度 | 中文锚 | English anchor |
| --- | --- | --- |
| 用户理解 | 这轮因课堂权威依据不可用而失败；没有讲完 | This turn failed — required course material wasn’t available; it didn’t finish teaching |
| Conversation | 无法取得课程依据，本轮未成功讲解 | Couldn’t load the course authority; no successful explanation this turn |
| Panel | 不显示本轮完成／掌握 | No fake completion or mastery |
| Composer | 按 retry_mode：重试本轮／退出；禁止当讲完续聊 | Retry or leave per retry_mode; don’t continue as if taught |
| 与 restore_failed 分栏 | 「课程依据不可用」≠「课堂状态恢复失败」 | Authority unavailable ≠ session restore failed |
| 否决 | 缺稿＋通识长文＋轻 notice 冒充讲完 | Generic essay must not pass as taught |

### 5.2 限制帮助（limited · 扩展 R7～R8）

| 维度 | 中文锚 | English anchor |
| --- | --- | --- |
| 用户理解 | 原任务没完成；给了有课稿依据的一般帮助；没解释到那次真实执行 | Original task unfinished; general help only — didn’t explain that real run |
| Conversation | 本轮为限制帮助；无法解释该次真实执行结果 | Limited help — can’t explain that actual execution |
| Panel | 不宣称任务／掌握完成 | No task/mastery completion claim |
| Composer | 结束后按无 active 可发；**勿**套用 A 的整课失败禁用集 | Afterward, send like idle — not A’s full-fail set |
| 驱动 | 结构化 limited（或 R9 终名）；禁止只靠模型句子 | Structured flag drives UI |

### 5.3 R8 · T05-B（降级成功 · L2）

| 维度 | 中文锚 | English anchor |
| --- | --- | --- |
| 用户理解 | 这轮讲解已成功提交，但少了可选上下文；未宣称掌握／结课／用了缺失信息 | Explanation submitted successfully, with optional context missing — no mastery/course-complete claims |
| Conversation notice（主） | 已讲解，但缺少部分可选上下文 | Taught, but some optional context was missing |
| Pill（辅，可选） | 降级 | Degraded |
| Panel | 课稿节点权威不变；禁结课庆祝 | Same syllabus nodes; no course-complete celebration |
| Composer | 本轮成功结束后可继续发 | Can send after successful turn |
| 否决 | 无 notice 装作全上下文；因 optional 缺失强制失败 | No silent full-context; don’t fail only for optional miss |

### 5.4 notice 落点（冻结）

**对话内 notice（主）+ 可选顶栏 Status Pill（辅）**；同轮可见；禁止仅 toast。与织梦单 Store 投影一致。

---

## 6. C-TD-04 执行说明

| 项 | 处置 |
| --- | --- |
| 要求 | 流光文首契约引用改为**直链**补丁路径；去掉「若尚未落盘」对冲句 |
| 执行 | [交互技术设计](./流光-RELEASE-1.0-交互技术设计.md) 文首「一致性契约」行仅保留直链至 [跨文档一致性契约补丁](../specs/穹顶-RELEASE-1.0-跨文档一致性契约补丁.md)，声明补丁**已落盘且同效力**；无「若尚未落盘／若节尚未落盘」对冲 |
| 本稿 | 文首同样直链同一补丁 |

---

## 7. 明确不扩大（Out）

| Out | 说明 |
| --- | --- |
| 完整审批面板／产品化入口 | §3.6；M8 修正 ≠ 产品化准入 |
| 对话内运行代码主路径 | §21.2④；Tool 链偷开否决 |
| 全站 Agent 壳 | §21.2⑥ |
| Agent 改课路径 CTA | §21.2⑤ |
| 丹青视觉大改 | IMPACT 未调度 |

---

## 8. 交接短卡（流光 → 北辰）

| 项 | 内容 |
| --- | --- |
| **完成** | 阶段② IX-C1～C4／R7～R8／IX-A6 三断言／C-TD-04 编码前冻结声明已落盘 |
| **权威路径** | `design/流光-RELEASE-1.0-阶段②-IX冻结.md`（本文）；机制对照 `specs/穹顶-RELEASE-1.0-跨文档一致性契约补丁.md`（M8） |
| **已决** | Q-02＝A；M8；IX-C* 终稿选项（合并「停止并求助」+ cancelled 自动发；notice 对话内主）；审批产品化仍 Out |
| **未决 Q** | 无（交互侧 open＝0）；编码准入待北辰汇总后**用户**确认 |
| **下一角色** | **北辰**汇总阶段②各包 → **用户**确认编码准入 |
| **下一步唯一动作** | 北辰将本文纳入阶段②闭合包；**禁止**在用户编码准入前调度织梦按终稿写业务 UI |
