# LearningChat

`LearningChat` 是受控聊天视图。`message/` 保存消息契约、渲染容器和默认插件；`composer/` 保存输入区；`attachments/` 保存消息和输入区共用的附件展示。调用方管理消息、输入、附件、模型和请求状态，组件不请求后端。

## 消息与插件

`LearningChatMessage` 与参考 `ThreadMessage` 的消息形态兼容：`id`、`role` 为必填，`text` 或 `content` 用于纯文本，助手还可带 `markdown`、`status`、`reasoning`、`toolGroup`、`tools`、`listItems`、`image`、`sourceGroup`、`sources` 和 `actions`。用户消息可带 `attachments`。

默认插件按以下顺序组合消息片段：

- 用户：`user-attachments`、`user-text`。
- 助手推理与工具：`assistant-reasoning`、`assistant-tool-group`、`assistant-tools`。
- 助手状态与内容：`assistant-streaming`、`assistant-skeleton`、`assistant-text`、`assistant-list`、`assistant-image`。
- 助手来源与动作：`assistant-source-group`、`assistant-sources`、`assistant-actions`。

每个插件提供 `id`、`role`、`matches(message)` 和 `render(message, context)`；`order` 控制片段位置。所有匹配插件都会渲染。外部插件使用默认插件的 ID 时会替换该片段，并在未指定 `order` 时继承原位置；新 ID 默认排在 `order: 100`。更换 `plugins` 属性会在下次渲染生效。

```tsx
import type {
  LearningChatMessage,
  LearningChatMessagePlugin,
} from '@/views/learning-chat';

interface LessonMessage extends LearningChatMessage {
  kind?: 'lesson-card';
}

const lessonPlugin: LearningChatMessagePlugin<LessonMessage> = {
  id: 'lesson-card',
  role: 'assistant',
  order: 65,
  matches: (message) => message.kind === 'lesson-card',
  render: (message) => <div data-slot="lesson-card">{message.content}</div>,
};
```

`onToolDecision(message, tool, decision)` 处理工具批准或拒绝；`onMessageAction(message, action)` 处理复制、重试和反馈。没有处理器时相关操作不会执行。插件的 `matches` 应保持无副作用。

## 输入与工具栏

`value`、`status`、`onValueChange`、`onSubmit` 和 `onStop` 控制输入与发送。`onSubmit` 收到去除首尾空白的文本；仅附件发送时收到空字符串，附件从受控 `attachments` 属性读取。调用方负责发送后清空输入与附件，并管理文件预览 URL 的释放。

`isDisabled` 可禁用输入和发送，`maxLength` 限制文本长度，`stickToBottomKey` 可在流式内容更新时保持消息滚动到底部。

`inputLabel` 设置输入区的无障碍名称；`inputDescriptionId` 可关联外部禁用原因。`footer` 渲染在输入壳下方，可放按钮和结构化内容。

传入 `onFilesSelected` 后显示附件按钮；`attachments` 与 `onAttachmentRemove` 控制预览和移除。传入 `models` 后显示模型选择器；`modelId` 与 `onModelChange` 控制选中项。`toolbarStart`、`toolbarEnd` 和 `footer` 可注入额外内容。所有可见文案由 `labels` 提供，以便调用方配置 i18n。

`LearningChat` 的高度由父容器决定。`frontend/src/app/[locale]/test/page.tsx` 使用 `LearningChatDemo` 展示参考消息数据和工具栏。
