---
name: frontend-ui
description: >-
  LearningAgent frontend/src/components chat component library (PromptInput, ChatMessage,
  Markdown, ChatTool, etc.). Use when building or editing AI chat UI, composer,
  message bubbles, streaming markdown, tool calls, citations, attachments, or
  importing from @/components/*.
---

# frontend/src/components

本地 AI 聊天表面组件（非 `@heroui-pro/react` 再导出）。实现前**只读索引，再按需加载组件文档**。

## 渐进加载（必遵）

1. 先读 [`frontend/src/components/docs/index.md`](../../../frontend/src/components/docs/index.md)。
2. 按任务从索引表选 **1～3** 个组件文档打开（同目录下的 `*.md`）。
3. 需要跨包约定时再读 [`conventions.md`](../../../frontend/src/components/docs/conventions.md)。
4. 文档与源码冲突时以 `frontend/src/components/<package>/` 源码为准。

**禁止**一次性把 `docs/` 下所有组件文档读进上下文。

## 硬约定（摘要）

- 导入：`@/components/<package>`。
- 交互：HeroUI / React Aria 用 `onPress`，不用 `onClick`。
- 样式：BEM 在 `*.styles.ts` + `src/themes/chat/*.css`，经 `src/themes/globals.css` 引入。
- Compound：`X.Sub`；例外 `ChatMessage` / `ChatLoader` 为命名空间。

## 场景 → 文档

| 场景 | 打开 |
| --- | --- |
| 完整聊天页 | index → chat-conversation → chat-message → markdown → prompt-input |
| 流式回复 | markdown → code-block → chat-loader |
| 工具调用 | chat-tool → code-block → text-shimmer |
| 引用 | chat-source → hover-card |
| 输入 + 建议 | prompt-input → prompt-suggestion → chat-attachment |
