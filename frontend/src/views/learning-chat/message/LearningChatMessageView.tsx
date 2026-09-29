'use client';

import { Fragment } from 'react';
import { ChatMessage } from '@/components/chat-message';
import { defaultLearningChatMessagePlugins } from '@/views/learning-chat/message/plugins';
import { resolveLearningChatMessagePlugins } from '@/views/learning-chat/message/resolve-plugins';
import type {
  LearningChatMessage,
  LearningChatMessagePlugin,
  LearningChatRenderContext,
} from '@/views/learning-chat/message/types';

export interface LearningChatMessageViewProps<
  TMessage extends LearningChatMessage,
> {
  context: LearningChatRenderContext<TMessage>;
  message: TMessage;
  plugins: readonly LearningChatMessagePlugin<TMessage>[];
}

export function LearningChatMessageView<TMessage extends LearningChatMessage>({
  context,
  message,
  plugins,
}: LearningChatMessageViewProps<TMessage>) {
  const renderers = resolveLearningChatMessagePlugins(
    message,
    defaultLearningChatMessagePlugins as unknown as readonly LearningChatMessagePlugin<TMessage>[],
    plugins
  );
  const parts = renderers.map((plugin) => (
    <Fragment key={plugin.id}>{plugin.render(message, context)}</Fragment>
  ));

  if (message.role === 'user') {
    return (
      <ChatMessage.Assistant>
        <ChatMessage.User>{parts}</ChatMessage.User>
        <ChatMessage.Avatar
          alt={'User'}
          fallback={'User'}
          show={true}
          src={'/logo.png'}
        />
      </ChatMessage.Assistant>
    );
  }

  return (
    <ChatMessage.Assistant>
      <ChatMessage.Avatar
        alt={message.avatar?.alt ?? context.labels.assistantAvatar}
        fallback={
          message.avatar?.fallback ?? context.labels.assistantAvatarFallback
        }
        show={message.showAvatar ?? true}
        src={message.avatar?.src ?? '/logo.png'}
      />
      <ChatMessage.Body>{parts}</ChatMessage.Body>
    </ChatMessage.Assistant>
  );
}
