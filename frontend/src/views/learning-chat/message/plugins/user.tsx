'use client';

import { ChatMessage } from '@/components/chat-message';
import { AttachmentList } from '@/views/learning-chat/attachments/AttachmentList';
import type { LearningChatMessagePlugin } from '@/views/learning-chat/message/types';

export const userMessagePlugins: readonly LearningChatMessagePlugin[] = [
  {
    id: 'user-attachments',
    matches: (message) => Boolean(message.attachments?.length),
    order: 10,
    render: (message) => (
      <AttachmentList
        attachments={message.attachments ?? []}
        className="mb-2"
      />
    ),
    role: 'user',
  },
  {
    id: 'user-text',
    matches: (message) => Boolean(message.text || message.content),
    order: 20,
    render: (message) => (
      <ChatMessage.Bubble>
        <ChatMessage.Content>
          {message.text ?? message.content}
        </ChatMessage.Content>
      </ChatMessage.Bubble>
    ),
    role: 'user',
  },
];
