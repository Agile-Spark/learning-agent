# frontend/src/components — AI 组件文档索引

供 Agent / 开发者渐进式加载。**先读本文件**，再按任务只打开需要的组件文档，勿一次性读完全部。

| 项       | 值                                                                                              |
| -------- | ----------------------------------------------------------------------------------------------- |
| 包根目录 | `frontend/src/components/`                                                                      |
| 导入别名 | `@/components/<package>`                                                                        |
| 样式     | `*.styles.ts`（BEM 类名）+ `frontend/src/themes/chat/*.css`（经 `src/themes/globals.css` 引入） |
| 约定详解 | [conventions.md](./conventions.md)                                                              |

## 渐进加载协议（给 AI）

1. 读完本索引与（必要时）[conventions.md](./conventions.md)。
2. 根据用户任务，从下表「何时加载」列选出 **1～3** 个组件文档。
3. 用 Read 工具打开对应 `docs/<name>.md`；需要 API 细节时再读源码 `frontend/src/components/<name>/`。
4. 若任务跨多个包，先看下方依赖图，再加载上游包文档。
5. 实现时：优先 compound API（`X.Sub`），交互用 `onPress`，样式类走 `data-slot` / 既有 BEM，勿内联一套新 Tailwind 主题。

## 组件目录

| 文档                                                 | 包                                  | 一句话                        | 何时加载                                      |
| ---------------------------------------------------- | ----------------------------------- | ----------------------------- | --------------------------------------------- |
| [prompt-input.md](./prompt-input.md)                 | `@/components/prompt-input`         | 输入框 / 发送 / 附件槽 / 队列 | 做 composer、发送、停止、token 输入、排队编辑 |
| [prompt-suggestion.md](./prompt-suggestion.md)       | `@/components/prompt-suggestion`    | 空态建议卡片/胶囊             | 空会话推荐提示词                              |
| [chat-conversation.md](./chat-conversation.md)       | `@/components/chat-conversation`    | 会话滚动容器                  | 消息列表、吸底、回底部按钮                    |
| [chat-message.md](./chat-message.md)                 | `@/components/chat-message`         | 用户/助手消息布局             | 气泡、头像、消息动作槽                        |
| [chat-message-actions.md](./chat-message-actions.md) | `@/components/chat-message-actions` | 复制/重试/赞踩预设            | 消息工具条                                    |
| [chat-loader.md](./chat-loader.md)                   | `@/components/chat-loader`          | 加载点/骨架                   | 等待回复、骨架屏                              |
| [markdown.md](./markdown.md)                         | `@/components/markdown`             | 静态/流式 Markdown            | 助手正文、流式渲染                            |
| [code-block.md](./code-block.md)                     | `@/components/code-block`           | 代码块 + 复制                 | Markdown 围栏、工具 JSON                      |
| [chain-of-thought.md](./chain-of-thought.md)         | `@/components/chain-of-thought`     | 推理折叠面板                  | CoT / thinking 展示                           |
| [chat-tool.md](./chat-tool.md)                       | `@/components/chat-tool`            | 工具调用行 + 审批             | tool call、args/result、approve               |
| [chat-source.md](./chat-source.md)                   | `@/components/chat-source`          | 引用来源 chip                 | 引用、来源列表、hover 预览                    |
| [chat-attachment.md](./chat-attachment.md)           | `@/components/chat-attachment`      | 附件 chip / 选文件            | 附件预览、拖拽上传                            |
| [chat-list-view.md](./chat-list-view.md)             | `@/components/chat-list-view`       | 会话历史列表                  | 侧栏历史、会话切换                            |
| [list-view.md](./list-view.md)                       | `@/components/list-view`            | 通用可选列表                  | 自定义列表；ChatListView 底层                 |
| [hover-card.md](./hover-card.md)                     | `@/components/hover-card`           | 悬停预览                      | 来源预览等浮层                                |
| [chart-tooltip.md](./chart-tooltip.md)               | `@/components/chart-tooltip`        | 图表 tooltip                  | Recharts 提示层                               |
| [text-shimmer.md](./text-shimmer.md)                 | `@/components/text-shimmer`         | 流式闪烁文案                  | 工具/CoT 进行中文案                           |
| [icons.md](./icons.md)                               | `@/components/icons`                | 本地 SVG 图标                 | 需要图标名/导入路径                           |
| [utils.md](./utils.md)                               | `@/components/utils`                | compose / cookie / 快捷键     | 写样式辅助、cookie                            |

## 依赖图（按需上溯）

```
ChatListView ──► ListView
ChatSource ──► HoverCard
ChatTool / ChatToolGroup / ChainOfThought ──► TextShimmer
ChatTool / Markdown ──► CodeBlock
ChatMessageActions ──► ChatMessage
多数聊天包 ──► icons、utils/compose
```

## 场景速查

| 场景          | 建议加载                                                                 |
| ------------- | ------------------------------------------------------------------------ |
| 完整聊天页    | conventions → chat-conversation → chat-message → markdown → prompt-input |
| 流式助手回复  | markdown → code-block → chat-loader                                      |
| 工具调用 UI   | chat-tool → code-block → text-shimmer                                    |
| 引用/来源     | chat-source → hover-card                                                 |
| 输入区 + 建议 | prompt-input → prompt-suggestion → chat-attachment                       |
| 侧栏会话列表  | chat-list-view → list-view                                               |

## 维护

- 新增组件：补 `docs/<name>.md`，并在本表加一行。
- API 变更：先改源码，再同步对应文档；索引「一句话 / 何时加载」保持短。
- 权威实现仍是源码；文档冲突时以 `frontend/src/components/<package>/` 为准。
