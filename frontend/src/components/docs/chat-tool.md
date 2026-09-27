# @/components/chat-tool

> 工具调用块：状态、参数、结果、错误与审批操作；可与 `ChatToolGroup` 成组。

**导入:** `import { ChatTool, ChatToolGroup, mapToolStateToVisual } from '@/components/chat-tool'`  
**样式:** `themes/chat/chat-tool.css`  
**客户端:** `'use client'` 是

## 何时使用

- 展示 Agent tool call / result / error
- 需要人工 Approve / Reject

## Anatomy

```tsx
<ChatTool state={state}>
  <ChatTool.Trigger>
    <ChatTool.StatusIcon />
    <ChatTool.Meta />
  </ChatTool.Trigger>
  <ChatTool.Content>
    <ChatTool.Args />
    <ChatTool.Result />
    <ChatTool.Error />
    <ChatTool.Approval>
      <ChatTool.ApprovalActions>
        <ChatTool.Approve />
        <ChatTool.Reject />
      </ChatTool.ApprovalActions>
    </ChatTool.Approval>
  </ChatTool.Content>
</ChatTool>

<ChatToolGroup>
  <ChatToolGroup.Trigger />
  <ChatToolGroup.Content>{/* tools */}</ChatToolGroup.Content>
</ChatToolGroup>
```

## 关键 API

| Prop / API             | 说明                           |
| ---------------------- | ------------------------------ |
| `state`                | Root **必填**，`ToolPartState` |
| `mapToolStateToVisual` | 状态 → 视觉映射辅助            |

子件：`Trigger`、`StatusIcon`、`Meta`、`Content`、`Args`、`Result`、`Error`、`Approval`、`ApprovalActions`、`Approve`、`Reject`；Group：`Trigger`、`Content`。

## 最小示例

```tsx
<ChatTool state="output-available">
  <ChatTool.Trigger>
    <ChatTool.StatusIcon />
    <ChatTool.Meta>search</ChatTool.Meta>
  </ChatTool.Trigger>
  <ChatTool.Content>
    <ChatTool.Result>{JSON.stringify(result)}</ChatTool.Result>
  </ChatTool.Content>
</ChatTool>
```

## 依赖

- `@/components/code-block`、`@/components/text-shimmer`
- `ToolPartState` 类型见包内 `chat-tool.types`

## 注意

- Root 缺少 `state` 会破坏状态图标与样式。
- 审批按钮用 `onPress`。
- 用 `mapToolStateToVisual` 保持与系统状态枚举一致，勿手写类名分支。
