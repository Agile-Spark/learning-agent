# @/components/chat-attachment

> 聊天附件展示、分组与选择/拖放输入。

**导入:** `import { ChatAttachment, ChatAttachmentGroup, ChatAttachmentInput, formatChatAttachmentSize, inferChatAttachmentFileKind, inferChatAttachmentMediaType } from '@/components/chat-attachment'`  
**样式:** `themes/chat/chat-attachment.css`  
**客户端:** `'use client'` 是

## 何时使用

- 输入区或消息中展示文件/图片附件
- 需要 Dropzone 或触发器选文件

## Anatomy

```tsx
<ChatAttachment>
  <ChatAttachment.Preview />
  <ChatAttachment.Icon />
  <ChatAttachment.Info>
    <ChatAttachment.Name />
    <ChatAttachment.Size />
  </ChatAttachment.Info>
  <ChatAttachment.Remove />
</ChatAttachment>

<ChatAttachmentGroup>{/* items */}</ChatAttachmentGroup>

<ChatAttachmentInput>
  <ChatAttachmentInput.Trigger />
  <ChatAttachmentInput.Dropzone />
</ChatAttachmentInput>
```

## 关键 API

| API                            | 说明            |
| ------------------------------ | --------------- |
| `formatChatAttachmentSize`     | 体积格式化      |
| `inferChatAttachmentFileKind`  | 推断文件种类    |
| `inferChatAttachmentMediaType` | 推断 media type |

子件见 Anatomy；另有 `ChatAttachmentGroup`、`ChatAttachmentInput`。

## 最小示例

```tsx
<ChatAttachmentGroup>
  <ChatAttachment>
    <ChatAttachment.Icon />
    <ChatAttachment.Info>
      <ChatAttachment.Name>notes.pdf</ChatAttachment.Name>
      <ChatAttachment.Size>
        {formatChatAttachmentSize(2048)}
      </ChatAttachment.Size>
    </ChatAttachment.Info>
    <ChatAttachment.Remove onPress={remove} />
  </ChatAttachment>
</ChatAttachmentGroup>
```

## 依赖

- `@/components/icons`（文件类型图标）
- 常与 `@/components/prompt-input` 的 Attachments 槽组合

## 注意

- Remove / Trigger 用 `onPress`。
- 先用 helpers 推断 kind，再选图标，避免手写扩展名表。
