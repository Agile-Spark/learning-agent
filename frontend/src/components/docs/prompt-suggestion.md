# @/components/prompt-suggestion

> 空态 / 引导区的提示建议列表：标题、描述与可点击条目。

**导入:** `import { PromptSuggestion } from '@/components/prompt-suggestion'`  
**样式:** `themes/chat/prompt-suggestion.css`  
**客户端:** `'use client'` 是

## 何时使用

- 会话开始前展示推荐问题或快捷入口
- 需要 `pill` 或 `card` 两种建议视觉

## Anatomy

```tsx
<PromptSuggestion variant="card">
  <PromptSuggestion.Header>
    <PromptSuggestion.Title>Try asking</PromptSuggestion.Title>
    <PromptSuggestion.Description>
      Get started faster
    </PromptSuggestion.Description>
  </PromptSuggestion.Header>
  <PromptSuggestion.Group>
    <PromptSuggestion.Items>
      <PromptSuggestion.Item onPress={() => fill('…')} showEndIcon>
        <PromptSuggestion.ItemTitle>Summarize this</PromptSuggestion.ItemTitle>
      </PromptSuggestion.Item>
    </PromptSuggestion.Items>
  </PromptSuggestion.Group>
</PromptSuggestion>
```

## 关键 API

| Prop          | 位置 | 说明                      |
| ------------- | ---- | ------------------------- |
| `variant`     | Root | `pill` \| `card`          |
| `onPress`     | Item | 点击回调（HeroUI / Aria） |
| `showEndIcon` | Item | 是否显示末端图标          |

子件：`Header`、`Title`、`Description`、`Group`、`Items`、`Item`（及 `ItemTitle` 等）。

## 最小示例

```tsx
<PromptSuggestion variant="pill">
  <PromptSuggestion.Items>
    <PromptSuggestion.Item onPress={() => onPick('Explain this')}>
      Explain this
    </PromptSuggestion.Item>
  </PromptSuggestion.Items>
</PromptSuggestion>
```

## 依赖

- `@heroui/react`（按压交互）
- `@/components/icons`（末端图标等）

## 注意

- Item 用 `onPress`，不要写 `onClick`。
- `pill` / `card` 会影响布局密度，选一种贯穿整页即可。
