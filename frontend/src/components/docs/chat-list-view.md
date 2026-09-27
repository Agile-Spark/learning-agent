# @/components/chat-list-view

> 会话侧栏/历史列表的聊天专用行：图标、标题、预览与元信息。

**导入:** `import { ChatListView } from '@/components/chat-list-view'`  
**样式:** `themes/chat/chat-list-view.css`  
**客户端:** `'use client'` 是

## 何时使用

- 会话列表、线程切换
- 需要比通用 `ListView` 更贴聊天语义的行布局

## Anatomy

```tsx
<ChatListView density="comfortable">
  <ChatListView.Item>
    <ChatListView.Icon />
    <ChatListView.ItemContent>
      <ChatListView.Text>
        <ChatListView.Title />
        <ChatListView.Preview />
      </ChatListView.Text>
      <ChatListView.Meta />
    </ChatListView.ItemContent>
  </ChatListView.Item>
</ChatListView>
```

## 关键 API

| Prop      | 说明                       |
| --------- | -------------------------- |
| `density` | `comfortable` \| `compact` |

子件：`Item`、`ItemContent`、`Icon`、`Text`、`Title`、`Preview`、`Meta`。

## 最小示例

```tsx
<ChatListView density="compact">
  <ChatListView.Item>
    <ChatListView.ItemContent>
      <ChatListView.Text>
        <ChatListView.Title>Yesterday’s plan</ChatListView.Title>
        <ChatListView.Preview>You: …</ChatListView.Preview>
      </ChatListView.Text>
    </ChatListView.ItemContent>
  </ChatListView.Item>
</ChatListView>
```

## 依赖

- `@/components/list-view`（底层包装）

## 注意

- 需要虚拟化长列表时，确认底层 `ListView` 的 `virtualized` 能力是否已接通；本包装主打聊天行语义。
- 行点击交互走 ListView / Aria 约定，用 `onPress`。
