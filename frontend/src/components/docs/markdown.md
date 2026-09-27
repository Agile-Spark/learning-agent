# @/components/markdown

> 渲染 Markdown 字符串；流式场景用 `StreamMarkdown`。

**导入:** `import { Markdown, StreamMarkdown } from '@/components/markdown'`  
**样式:** `themes/chat/markdown.css`  
**客户端:** `'use client'` 是

## 何时使用

- 助手消息正文（GFM、换行）
- 流式输出需要 caret / 动画时用 `StreamMarkdown`

## Anatomy

```tsx
{/* 非 Object.assign compound；两个独立组件 */}
<Markdown>{md}</Markdown>

<StreamMarkdown isStreaming animated caret>
  {partialMd}
</StreamMarkdown>
```

## 关键 API

| 组件             | Prop                 | 说明                |
| ---------------- | -------------------- | ------------------- |
| `Markdown`       | `children`           | Markdown **字符串** |
| `StreamMarkdown` | `isStreaming`        | 是否仍在流式        |
|                  | `animated` / `caret` | 动画与光标          |
|                  | `controls`           | 流式控件相关        |

## 最小示例

```tsx
<Markdown>{'**Bold** and `code`'}</Markdown>

<StreamMarkdown isStreaming={status === 'streaming'}>
  {streamedText}
</StreamMarkdown>
```

## 依赖

- `@/components/code-block`（代码围栏）
- `react-markdown`、`marked`、`streamdown`、`remark-gfm`、`remark-breaks`

## 注意

- `children` 必须是 string，不要塞 React 节点树当 Markdown 源。
- 不是 compound：`Markdown.Xxx` 不存在；流式用 `StreamMarkdown`。
