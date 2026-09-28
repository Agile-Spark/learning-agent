'use client';

import { ChatSource, ChatSources } from '@/components/chat-source';
import type {
  LearningChatMessagePlugin,
  LearningChatSource,
} from '@/views/learning-chat/message/types';

function renderSource(source: LearningChatSource, key: string) {
  if (source.sourceType === 'url') {
    return (
      <ChatSource
        key={key}
        description={source.description}
        href={source.url}
        sourceType="url"
        title={source.title}
      />
    );
  }

  return <ChatSource key={key} sourceType="document" title={source.title} />;
}

const isComplete = (status: string | undefined) =>
  !status || status === 'complete';

export const sourceMessagePlugins: readonly LearningChatMessagePlugin[] = [
  {
    id: 'assistant-source-group',
    matches: (message) =>
      isComplete(message.status) && Boolean(message.sourceGroup),
    order: 80,
    render: (message) =>
      message.sourceGroup ? (
        <ChatSources defaultExpanded={false}>
          <ChatSources.Trigger>{message.sourceGroup.label}</ChatSources.Trigger>
          <ChatSources.Content>
            <ChatSources.List>
              {message.sourceGroup.sources.map((source, index) =>
                renderSource(
                  source,
                  `${source.sourceType}-${source.title}-${index}`
                )
              )}
            </ChatSources.List>
          </ChatSources.Content>
        </ChatSources>
      ) : null,
    role: 'assistant',
  },
  {
    id: 'assistant-sources',
    matches: (message) =>
      isComplete(message.status) && Boolean(message.sources?.length),
    order: 90,
    render: (message) =>
      message.sources?.map((source, index) =>
        renderSource(source, `${source.sourceType}-${source.title}-${index}`)
      ),
    role: 'assistant',
  },
];
