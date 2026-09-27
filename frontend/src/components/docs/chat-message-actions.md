# @/components/chat-message-actions

> 助手消息常用操作：复制、重新生成、赞踩与更多菜单。

**导入:** `import { ChatMessageActions } from '@/components/chat-message-actions'`  
**样式:** `themes/chat/chat-message-actions.css`  
**客户端:** `'use client'` 是

## 何时使用

- 助手气泡底部需要标准反馈/复制控件
- 希望与 `ChatMessage.Actions` 槽位对齐

## Anatomy

```tsx
<ChatMessageActions>
  <ChatMessageActions.Copy isCopied={copied} onPress={copy} />
  <ChatMessageActions.Regenerate onPress={regen} />
  <ChatMessageActions.ThumbsUp onPress={up} />
  <ChatMessageActions.ThumbsDown onPress={down} />
  <ChatMessageActions.Menu>{/* more */}</ChatMessageActions.Menu>
</ChatMessageActions>
```

## 关键 API

| 子件                                     | 要点                    |
| ---------------------------------------- | ----------------------- |
| `Copy`                                   | `isCopied` 控制已复制态 |
| `Regenerate` / `ThumbsUp` / `ThumbsDown` | 按压回调                |
| `Menu`                                   | 更多操作容器            |

另导出配套图标槽位（见包内 icons 相关导出）。

## 最小示例

```tsx
<ChatMessage.Actions>
  <ChatMessageActions>
    <ChatMessageActions.Copy isCopied={false} onPress={handleCopy} />
    <ChatMessageActions.Regenerate onPress={handleRegen} />
  </ChatMessageActions>
</ChatMessage.Actions>
```

## 依赖

- `@/components/chat-message`（槽位语境）
- `motion`
- `@/components/icons`

## 注意

- 用 `onPress`，不要 `onClick`。
- `Copy` 的视觉态靠 `isCopied`，业务侧自行在复制成功后切换。
