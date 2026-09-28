'use client';

import { ChatLoader } from '@/components/chat-loader';
import { ChatMessage } from '@/components/chat-message';
import { StreamMarkdown } from '@/components/markdown';
import { TextShimmer } from '@/components/text-shimmer';
import type { LearningChatMessagePlugin } from '@/views/learning-chat/message/types';

export const statusMessagePlugins: readonly LearningChatMessagePlugin[] = [
  {
    id: 'assistant-streaming',
    matches: (message) => message.status === 'streaming',
    order: 40,
    render: (message) => (
      <>
        {message.markdown ? (
          <ChatMessage.Content>
            <StreamMarkdown isStreaming>{message.markdown}</StreamMarkdown>
          </ChatMessage.Content>
        ) : message.text || message.content ? (
          <TextShimmer>{message.text ?? message.content}</TextShimmer>
        ) : null}
        <ChatLoader.Dots />
      </>
    ),
    role: 'assistant',
  },
  {
    id: 'assistant-skeleton',
    matches: (message) => message.status === 'skeleton',
    order: 40,
    render: (message, { labels }) => (
      <ChatLoader.Skeleton label={message.loaderLabel ?? labels.loading} />
    ),
    role: 'assistant',
  },
];
