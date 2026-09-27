# @/components/text-shimmer

> 单行文字闪烁/扫光效果，用于流式或加载中的标签。

**导入:** `import { TextShimmer } from '@/components/text-shimmer'`  
**样式:** `themes/chat/text-shimmer.css`  
**客户端:** `'use client'` 是

## 何时使用

- 思维链、工具状态等「进行中」文案
- 需要轻量动效但不引入完整 Loader

## Anatomy

```tsx
<TextShimmer>Thinking…</TextShimmer>
```

## 关键 API

| Prop       | 说明     |
| ---------- | -------- |
| `children` | 展示文本 |

单一组件，非 compound。

## 最小示例

```tsx
{
  isStreaming ? <TextShimmer>Generating</TextShimmer> : <span>Done</span>;
}
```

## 依赖

- 被 `@/components/chain-of-thought`、`@/components/chat-tool` 使用

## 注意

- 结束后应卸载或换成静态文本，避免动画空转。
- 不要用于大段正文；仅短标签。
