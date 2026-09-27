# @/components/chain-of-thought

> 可折叠的思维链 / 步骤列表，流式时配合文字闪烁。

**导入:** `import { ChainOfThought } from '@/components/chain-of-thought'`  
**样式:** `themes/chat/chain-of-thought.css`  
**客户端:** `'use client'` 是

## 何时使用

- 展示模型中间推理步骤或工具规划步骤
- 流式进行中需视觉提示（`isStreaming`）

## Anatomy

```tsx
<ChainOfThought isStreaming={streaming}>
  <ChainOfThought.Trigger>Thinking</ChainOfThought.Trigger>
  <ChainOfThought.Content>
    <ChainOfThought.Steps>
      <ChainOfThought.Step label="Plan" />
      <ChainOfThought.Step label="Act" />
    </ChainOfThought.Steps>
  </ChainOfThought.Content>
</ChainOfThought>
```

## 关键 API

| Prop          | 位置 | 说明     |
| ------------- | ---- | -------- |
| `isStreaming` | Root | 流式中   |
| `label`       | Step | 步骤文案 |

子件：`Trigger`、`Content`、`Steps`、`Step`。

## 最小示例

```tsx
<ChainOfThought isStreaming>
  <ChainOfThought.Trigger>Reasoning</ChainOfThought.Trigger>
  <ChainOfThought.Content>
    <ChainOfThought.Steps>
      <ChainOfThought.Step label="Gather context" />
    </ChainOfThought.Steps>
  </ChainOfThought.Content>
</ChainOfThought>
```

## 依赖

- `@/components/text-shimmer`

## 注意

- 流式结束务必把 `isStreaming` 设为 `false`，避免闪烁常亮。
- Trigger/Content 成对使用，保持折叠可访问性。
