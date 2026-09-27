# @/components/chat-conversation

> 会话滚动容器：内容区、底部锚点与「滚到底」按钮。

**导入:** `import { ChatConversation } from '@/components/chat-conversation'`  
**样式:** `themes/chat/chat-conversation.css`  
**客户端:** `'use client'` 是

## 何时使用

- 消息列表需要自动贴底 / 流式增长时跟滚
- 需要用户手动向上滚动后显示 ScrollButton

## Anatomy

```tsx
<ChatConversation initial="smooth" resize="instant">
  <ChatConversation.Content>
    {/* messages */}
    <ChatConversation.ScrollAnchor />
  </ChatConversation.Content>
  <ChatConversation.ScrollButton />
</ChatConversation>
```

## 关键 API

| Prop               | 说明                                      |
| ------------------ | ----------------------------------------- |
| `initial`          | 首次滚动：`instant` \| `smooth`           |
| `resize`           | 内容高度变化时滚动：`instant` \| `smooth` |
| `stickToBottomKey` | 值变化时强制滚到最新消息                  |

子件：`Content`、`ScrollAnchor`、`ScrollButton`。

## 最小示例

```tsx
<ChatConversation>
  <ChatConversation.Content>
    {messages.map((m) => (
      <div key={m.id}>{m.text}</div>
    ))}
    <ChatConversation.ScrollAnchor />
  </ChatConversation.Content>
  <ChatConversation.ScrollButton />
</ChatConversation>
```

## 依赖

- `@/components/icons`（`ChevronDown`）

## 注意

- `ScrollAnchor` 应放在消息列表末尾，否则贴底行为会偏移。
- `initial` / `resize` 选错会导致流式输出时跳动或跟不上；流式场景常用 `resize="instant"`。
