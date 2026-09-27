# @/components/list-view

> 通用列表：主/次变体、可选虚拟化与行高。

**导入:** `import { ListView } from '@/components/list-view'`  
**样式:** `themes/chat/list-view.css`  
**客户端:** `'use client'` 是

## 何时使用

- 非聊天语义的可选列表、设置项、导航行
- 需要 `virtualized` 的长列表

## Anatomy

```tsx
<ListView variant="primary" virtualized rowHeight={48}>
  <ListView.Item>
    <ListView.ItemContent>
      <ListView.Title>Item</ListView.Title>
      <ListView.Description>Secondary</ListView.Description>
    </ListView.ItemContent>
    <ListView.ItemAction />
  </ListView.Item>
</ListView>
```

## 关键 API

| Prop          | 说明                     |
| ------------- | ------------------------ |
| `variant`     | `primary` \| `secondary` |
| `virtualized` | 是否虚拟化               |
| `rowHeight`   | 虚拟化行高               |

子件：`Item`、`ItemContent`、`Title`、`Description`、`ItemAction`。

## 最小示例

```tsx
<ListView variant="secondary">
  <ListView.Item>
    <ListView.ItemContent>
      <ListView.Title>Preferences</ListView.Title>
      <ListView.Description>Language & theme</ListView.Description>
    </ListView.ItemContent>
  </ListView.Item>
</ListView>
```

## 依赖

- 可被 `@/components/chat-list-view` 包装

## 注意

- 开启 `virtualized` 时必须提供合理 `rowHeight`，否则滚动位置会错位。
- 聊天侧栏优先用 `ChatListView`，避免重复造行布局。
