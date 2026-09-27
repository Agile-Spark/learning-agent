# @/components/chat-source

> 引用来源卡片：URL / 文档预览，以及多来源折叠列表。

**导入:** `import { ChatSource, ChatSources } from '@/components/chat-source'`  
**样式:** `themes/chat/chat-source.css`  
**客户端:** `'use client'` 是

## 何时使用

- 消息脚注、RAG 引用、外链预览
- 多来源用 `ChatSources` 折叠展示

## Anatomy

```tsx
<ChatSource
  href="https://example.com"
  title="Example"
  description="…"
  faviconUrl="/favicon.ico"
  sourceType="url"
  enablePreview
>
  <ChatSource.Trigger>
    <ChatSource.Icon />
    <ChatSource.Title />
  </ChatSource.Trigger>
  <ChatSource.Preview />
</ChatSource>

<ChatSources>
  <ChatSources.Trigger>Sources</ChatSources.Trigger>
  <ChatSources.Content>
    <ChatSources.List>{/* ChatSource items */}</ChatSources.List>
  </ChatSources.Content>
</ChatSources>
```

## 关键 API

| Prop                             | 位置       | 说明                |
| -------------------------------- | ---------- | ------------------- |
| `href` / `title` / `description` | ChatSource | 链接与文案          |
| `faviconUrl`                     | ChatSource | 站点图标            |
| `sourceType`                     | ChatSource | `url` \| `document` |
| `enablePreview`                  | ChatSource | 是否启用预览        |

子件：`Trigger`、`Icon`、`DocumentIcon`、`Title`、`Preview`；`ChatSources`：`Trigger`、`Content`、`List`。

## 最小示例

```tsx
<ChatSource href="https://docs.example.com" title="Docs" sourceType="url">
  <ChatSource.Trigger>
    <ChatSource.Icon />
    <ChatSource.Title />
  </ChatSource.Trigger>
</ChatSource>
```

## 依赖

- `@/components/hover-card`

## 注意

- `document` 与 `url` 图标槽不同（`DocumentIcon` vs `Icon`）。
- 预览依赖 HoverCard 延迟；勿再包一层冲突的 hover 层。
