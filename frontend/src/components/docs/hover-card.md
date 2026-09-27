# @/components/hover-card

> 悬停浮层：触发器、内容与箭头，带开关延迟。

**导入:** `import { HoverCard } from '@/components/hover-card'`  
**样式:** `themes/chat/hover-card.css`  
**客户端:** `'use client'` 是

## 何时使用

- 预览轻量信息（来源、用户、摘要）而不打断点击流
- 需要可配置 open/close 延迟

## Anatomy

```tsx
<HoverCard openDelay={700} closeDelay={300}>
  <HoverCard.Trigger>Hover me</HoverCard.Trigger>
  <HoverCard.Content>
    Preview
    <HoverCard.Arrow />
  </HoverCard.Content>
</HoverCard>
```

## 关键 API

| Prop         | 默认  | 说明        |
| ------------ | ----- | ----------- |
| `openDelay`  | `700` | 打开延迟 ms |
| `closeDelay` | `300` | 关闭延迟 ms |

子件：`Trigger`、`Content`、`Arrow`。

## 最小示例

```tsx
<HoverCard>
  <HoverCard.Trigger>docs</HoverCard.Trigger>
  <HoverCard.Content>
    Short description
    <HoverCard.Arrow />
  </HoverCard.Content>
</HoverCard>
```

## 依赖

- React Aria / HeroUI 悬停模式（包内实现）
- 被 `@/components/chat-source` 使用

## 注意

- 默认延迟偏长，避免误触；嵌套 HoverCard 易冲突。
- 触控设备无可靠 hover，重要操作勿只放在 HoverCard 内。
