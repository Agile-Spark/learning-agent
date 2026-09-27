# @/components/code-block

> 语法高亮代码块：标题栏、代码区与复制按钮。

**导入:** `import { CodeBlock } from '@/components/code-block'`  
**样式:** `themes/chat/code-block.css`  
**客户端:** `'use client'` 是

## 何时使用

- Markdown 围栏或独立展示源码
- 需要一键复制

## Anatomy

```tsx
<CodeBlock>
  <CodeBlock.Header>tsx</CodeBlock.Header>
  <CodeBlock.Code code={src} language="tsx" />
  <CodeBlock.CopyButton />
</CodeBlock>
```

## 关键 API

| 子件         | Prop       | 说明               |
| ------------ | ---------- | ------------------ |
| `Code`       | `code`     | 源码字符串（必填） |
|              | `language` | 高亮语言           |
| `Header`     | children   | 语言/标题展示      |
| `CopyButton` | —          | 复制               |

## 最小示例

```tsx
<CodeBlock>
  <CodeBlock.Header>bash</CodeBlock.Header>
  <CodeBlock.Code code="yarn dev" language="bash" />
  <CodeBlock.CopyButton />
</CodeBlock>
```

## 依赖

- `shiki`

## 注意

- `Code` 需要 `code` 字符串，不要只靠 children 传源码。
- 语言标识需与 shiki 支持的一致，否则可能退化为纯文本。
