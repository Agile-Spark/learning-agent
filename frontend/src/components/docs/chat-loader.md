# @/components/chat-loader

> 聊天场景加载指示：点阵、脉冲、旋转与骨架块。

**导入:** `import { ChatLoader } from '@/components/chat-loader'`  
**样式:** `themes/chat/chat-loader.css`  
**客户端:** `'use client'` 是

## 何时使用

- 等待首 token / 工具结果时的轻量指示
- 列表或气泡占位骨架

## Anatomy

```tsx
{/* 无 callable Root */}
<ChatLoader.Dots size="md" />
<ChatLoader.Pulse size="sm" />
<ChatLoader.Spinner size="lg" />
<ChatLoader.Skeleton>
  <ChatLoader.SkeletonAvatar />
  <ChatLoader.SkeletonBlock />
  <ChatLoader.SkeletonLine />
</ChatLoader.Skeleton>
```

## 关键 API

| 成员                                                             | 说明                 |
| ---------------------------------------------------------------- | -------------------- |
| `Dots` / `Pulse` / `Spinner`                                     | 动画指示器           |
| `Skeleton` / `SkeletonAvatar` / `SkeletonBlock` / `SkeletonLine` | 骨架                 |
| `size`                                                           | `sm` \| `md` \| `lg` |

## 最小示例

```tsx
{
  isWaiting ? <ChatLoader.Dots size="md" /> : null;
}
```

## 依赖

- 无强依赖 sibling 包；样式走 `themes/chat`

## 注意

- 与 `ChatMessage` 一样是命名空间，不要调用 `<ChatLoader />`。
- 流式正文进行中优先用内容本身 + `status`，不要叠多层 Loader。
