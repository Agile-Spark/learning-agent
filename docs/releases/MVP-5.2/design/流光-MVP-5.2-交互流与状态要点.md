# 流光 · MVP-5.2 交互流与状态要点

| 项目 | 内容 |
| --- | --- |
| 状态 | 需求评审增量（书面要点，非完整 RP） |
| 日期 | 2026-09-17 |
| 权威评审结论 | [../reviews/流光-MVP-5.2-交互评审.md](../reviews/流光-MVP-5.2-交互评审.md) |
| 产品输入 | [../product/北辰-MVP-5.2-需求评审包.md](../product/北辰-MVP-5.2-需求评审包.md) |

> 实现前若北辰对 IX-B1～B4 有改裁，以评审结论修订为准回写本文。

---

## 1. 信息架构增量

```text
个人中心
  └─ 画像设置弹窗
       ├─ 角色 / Chat / 重新生成（既有）
       └─ [N-02] 确认保存整份画像（主 CTA）

学习目标 → 目标详情
  ├─ [N-04] 学习进度（学到哪 + 完成节点/阶段）
  ├─ 进入课堂
  └─ 项目进度（既有 ProjectPanel，文案区分）

课堂（二级）
  ├─ TeacherPanel
  │    ├─ phase / intensity / node（既有，与「学到哪」合并）
  │    ├─ [N-04] 完成节点/阶段摘要
  │    └─ [N-01 B4] DEV 调试（仅 DEV，默认折叠）
  └─ 消息流 + Composer
       ├─ [N-03] 恢复中 / 失败 / 空历史
       └─ [N-01] B1 加载失败 · B2 本轮已参考 · B3 折叠引用
```

---

## 2. N-01 消息流关系

### 2.1 结构（单条 assistant 成功回复）

```text
[user bubble]
[assistant bubble]
  └─ 正文
  └─ (可选) B2 一行轻量：「已参考近期对话」
  └─ (可选) B3 <details> 引用/摘要（默认折叠）
```

### 2.2 规则

| 元素 | 出现条件 | 禁止 |
| --- | --- | --- |
| B1 loading | turn 请求中 | 整页替换掉历史 |
| B1 error | turn 失败 | 仅 toast 无气泡落点 |
| B2 | 本轮确实用了近期 context | 会话顶永久横幅；无 context 仍显示 |
| B3 | 有可展示摘要/引用 | 展开刷全文 turns；无内容空壳 |
| B4 | DEV 构建 | 正式包 DOM；与 B2 同级强调 |

### 2.3 Turn 状态机

```text
composer_idle → submitting → (assistant_ok | assistant_fail)
assistant_fail → retry_same_text → submitting
```

---

## 3. N-02 CTA 状态机

```text
                    ┌─ C-t1 不满足 ──────────────────► hidden
满足 C-t1 ─────────┤
                    ├─ 无 D1 结构 ───────────────────► disabled_no_structure
                    └─ 有结构 ───────────────────────► ready
ready → saving → confirmed | ready_with_error
busy(chat|regen|role) → CTA 禁用
```

| 状态 | 可点 | 反馈 |
| --- | --- | --- |
| hidden | — | 不占主按钮位 |
| disabled_no_structure | 否 | 旁注原因 |
| ready | 是 | 主按钮文案「确认保存…」 |
| saving | 否 | 保存中 + aria-busy |
| ready_with_error | 是 | alert + 可重试 |
| confirmed | 按产品：可保持或短时禁用 | version/摘要更新；无二次弹窗 |

关闭弹窗 ≠ 确认定稿。

---

## 4. N-03 进入课堂恢复

```text
enter classroom
  → restoring（composer 禁用）
  → restored（hydrate turns + phase/node，滚至底）
  → restore_failed（alert + 重试；composer 禁用）
  → empty_history（权威无 turns；composer 可用）
```

| 区分 | 文案方向（i18n 键另定） |
| --- | --- |
| restoring | 正在恢复上次课堂… |
| restore_failed | 无法恢复对话，请重试 |
| empty_history | 沿用/微调 messagesEmpty（开始提问…） |

SSE reconnecting ≠ restoring。

---

## 5. N-04 进度块

### 5.1 字段（产品）

- 上次学到哪 ← `current_node_id` + phase（可读标签优先于裸 id，实现期映射）
- 完成节点/阶段 ← 穹顶裁后的可展示计数；**非**掌握度

### 5.2 课堂 vs TeacherPanel

- **合并**：不在消息列旁再开「进度 Card」与 TeacherPanel 并列重复 node/phase。
- TeacherPanel 内：原 dl 保留一处 node/phase；其下增加「已完成：x / y」类一行。

### 5.3 目标详情

- 「学习进度」块在进入课堂 CTA 旁、**ProjectPanel 之前**。
- 与课堂同源；标题避免「项目」。

### 5.4 一致性

```text
GoalDetail.progress ≡ Classroom.TeacherPanel.progress（同一投影）
```

---

## 6. 异常与权限（共性）

| 场景 | 处理 |
| --- | --- |
| 未登录 | 现网 AuthGate |
| 目标不可进课堂 | 现网 classroom gate |
| 网络失败 | 域内重试；保留已渲染内容 |
| 取消 | N-02 关窗不保存定稿；N-01 本轮不强制取消令牌 |

---

## 7. 交互验收要点（摘录）

- B2/B3 不遮挡最新正文；正式无 B4。
- N-02 禁用/失败可区分；无二次弹窗。
- N-03 三态可区分；重进有历史。
- N-04 两落点一致且不与项目进度、TeacherPanel 重复打架。
