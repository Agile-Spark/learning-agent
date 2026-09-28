'use client';

import { ChatMessage } from '@/components/chat-message';
import { Markdown } from '@/components/markdown';
import type { LearningChatMessagePlugin } from '@/views/learning-chat/message/types';

const isComplete = (status: string | undefined) =>
  !status || status === 'complete';

export const contentMessagePlugins: readonly LearningChatMessagePlugin[] = [
  {
    id: 'assistant-text',
    matches: (message) =>
      isComplete(message.status) &&
      Boolean(message.markdown || message.text || message.content),
    order: 50,
    render: (message) => (
      <ChatMessage.Content>
        <Markdown>
          {message.markdown || message.text || message.content || ''}
        </Markdown>
      </ChatMessage.Content>
    ),
    role: 'assistant',
  },
  {
    id: 'assistant-list',
    matches: (message) =>
      isComplete(message.status) && Boolean(message.listItems?.length),
    order: 60,
    render: (message) => (
      <ChatMessage.Content>
        <ol className="list-decimal space-y-1 pl-6">
          {message.listItems?.map((item, index) => (
            <li key={`${item}-${index}`}>{item}</li>
          ))}
        </ol>
      </ChatMessage.Content>
    ),
    role: 'assistant',
  },
  {
    id: 'assistant-image',
    matches: (message) => isComplete(message.status) && Boolean(message.image),
    order: 70,
    render: (message) =>
      message.image ? (
        <ChatMessage.Media>
          <img
            alt={message.image.alt}
            className="size-[341px] rounded-2xl object-cover"
            src={message.image.src}
          />
        </ChatMessage.Media>
      ) : null,
    role: 'assistant',
  },
];
