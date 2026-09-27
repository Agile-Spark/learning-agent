# @/components/prompt-input

> 聊天输入区：文本、附件、Token、工具栏与发送/停止，支持运行态锁定与队列。

**导入:** `import { PromptInput } from '@/components/prompt-input'`  
**样式:** `themes/chat/prompt-input.css`  
**客户端:** `'use client'` 是

## 何时使用

- 需要统一的 Agent / Chat 输入壳（含附件、Token、Send/Stop）
- 需根据 `ChatStatus` 控制提交与锁定，而不是自管按钮态

## Anatomy

```tsx
<PromptInput value={v} onValueChange={setV} onSubmit={send} status={status}>
  <PromptInput.Shell>
    <PromptInput.Content>
      <PromptInput.Attachments />
      <PromptInput.TextArea />
      <PromptInput.Tokens />
    </PromptInput.Content>
    <PromptInput.Toolbar>
      <PromptInput.ToolbarStart />
      <PromptInput.ToolbarEnd>
        <PromptInput.Send />
      </PromptInput.ToolbarEnd>
    </PromptInput.Toolbar>
  </PromptInput.Shell>
  <PromptInput.Queue>{/* Queue.List / Item … */}</PromptInput.Queue>
</PromptInput>
```

## 关键 API

| Prop                          | 说明                                                                                 |
| ----------------------------- | ------------------------------------------------------------------------------------ |
| `value` / `onValueChange`     | 受控文本                                                                             |
| `onSubmit` / `onStop`         | 提交与停止                                                                           |
| `status`                      | `ChatStatus`: `ready` \| `submitted` \| `streaming` \| `error`（优先于 `isPending`） |
| `layout` / `size` / `variant` | 外观                                                                                 |
| `maxHeight`                   | 输入区最大高度                                                                       |
| `isDisabled`                  | 禁用                                                                                 |
| `lockInputOnRun`              | 运行中锁定输入                                                                       |
| `allowSubmitWhileRunning`     | 运行中是否仍可提交                                                                   |

子件：`Shell`、`Content`、`Attachments`、`TextArea`、`TokenInput`、`Tokens`、`Token`、`TokenSuggestions`、`Toolbar`、`ToolbarStart`、`ToolbarEnd`、`Footer`、`Send`、`Action`、`Queue`（含 List/Item 等）。

## 最小示例

```tsx
<PromptInput
  value={text}
  onValueChange={setText}
  onSubmit={onSubmit}
  status="ready"
>
  <PromptInput.Shell>
    <PromptInput.Content>
      <PromptInput.TextArea placeholder="Ask anything…" />
    </PromptInput.Content>
    <PromptInput.Toolbar>
      <PromptInput.ToolbarEnd>
        <PromptInput.Send />
      </PromptInput.ToolbarEnd>
    </PromptInput.Toolbar>
  </PromptInput.Shell>
</PromptInput>
```

## 依赖

- `@/components/icons`
- `@heroui/react`
- `motion`（Queue 动效）

## 注意

- 用 `status` 驱动 Send/Stop，避免再叠一层 `isPending` 逻辑冲突。
- 交互控件用 `onPress`，不要用 `onClick`。
- `Queue` 子树结构较深，按导出的 Item 槽位组装，勿自造 DOM 层级。
