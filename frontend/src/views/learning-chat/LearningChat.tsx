'use client';

import { ChatConversation } from '@/components/chat-conversation';
import { LearningChatComposer } from './composer/LearningChatComposer';
import type { LearningChatProps } from './learning-chat.types';
import { LearningChatMessageView } from './message/LearningChatMessageView';
import type { LearningChatMessage } from './message/types';

export function LearningChat<TMessage extends LearningChatMessage>({
  className,
  emptyState,
  messages,
  onMessageAction,
  onToolDecision,
  plugins = [],
  stickToBottomKey,
  header,
  ...composerProps
}: LearningChatProps<TMessage>) {
  const { labels } = composerProps;

  return (
    <section
      className={['flex h-full min-h-0 flex-col overflow-hidden', className]
        .filter(Boolean)
        .join(' ')}
      data-slot="learning-chat"
    >
      <header>{header}</header>
      <ChatConversation
        className="min-h-0 flex-1"
        resize="instant"
        stickToBottomKey={stickToBottomKey}
      >
        <ChatConversation.Content className="flex flex-col">
          <div className="mx-auto flex w-full flex-col gap-8 px-4 pt-10 pb-6">
            {messages.length === 0 ? emptyState : null}
            {messages.map((message) => (
              <LearningChatMessageView
                key={message.id}
                context={{ labels, onMessageAction, onToolDecision }}
                message={message}
                plugins={plugins}
              />
            ))}
          </div>
          <ChatConversation.ScrollAnchor />
        </ChatConversation.Content>
        <ChatConversation.ScrollButton aria-label={labels.scrollToBottom} />
      </ChatConversation>
      <div className="shrink-0 px-4 pt-3 pb-4">
        <div className="mx-auto w-full">
          <LearningChatComposer {...composerProps} />
        </div>
      </div>
    </section>
  );
}
