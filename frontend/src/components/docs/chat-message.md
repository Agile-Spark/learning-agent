# @/components/chat-message

> 单条消息的布局命名空间：用户/助手气泡、正文、媒体、头像与操作槽。

**导入:** `import { ChatMessage } from '@/components/chat-message'`  
**样式:** `themes/chat/chat-message.css`  
**客户端:** `'use client'` 是

## 何时使用

- 渲染 User / Assistant 消息行
- 需要统一气泡、头像与 Actions 槽位

## Anatomy

```tsx
{/* 无可用的 ChatMessage() 根调用 — 命名空间对象 */}
<ChatMessage.User>
  <ChatMessage.Bubble>
    <ChatMessage.Body>
      <ChatMessage.Content>Hello</ChatMessage.Content>
    </ChatMessage.Body>
  </ChatMessage.Bubble>
</ChatMessage.User>

<ChatMessage.Assistant>
  <ChatMessage.Avatar alt="Assistant" />
  <ChatMessage.Bubble>
    <ChatMessage.Media />
    <ChatMessage.Body>
      <ChatMessage.Content>…</ChatMessage.Content>
      <ChatMessage.Actions>
        <ChatMessage.Action />
      </ChatMessage.Actions>
    </ChatMessage.Body>
  </ChatMessage.Bubble>
</ChatMessage.Assistant>
```

## 关键 API

- 命名空间（**无 callable Root**）：`User`、`Assistant`、`Bubble`、`Content`、`Media`、`Body`、`Avatar`、`Actions`、`Action`
- `Avatar`：**必须**提供 `alt`

## 最小示例

```tsx
<ChatMessage.Assistant>
  <ChatMessage.Avatar alt="AI" />
  <ChatMessage.Bubble>
    <ChatMessage.Body>
      <ChatMessage.Content>Streaming reply…</ChatMessage.Content>
    </ChatMessage.Body>
  </ChatMessage.Bubble>
</ChatMessage.Assistant>
```

## 依赖

- 常与 `@/components/chat-message-actions`、`@/components/markdown` 组合

## 注意

- 不要写 `<ChatMessage>`；用 `ChatMessage.User` / `ChatMessage.Assistant`。
- `Avatar` 缺 `alt` 会破坏无障碍。
- Actions 槽可放 `ChatMessageActions` 预置按钮，也可用 `ChatMessage.Action` 自定义。
