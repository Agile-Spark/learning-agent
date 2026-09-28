'use client';

import { ChatMessageActions } from '@/components/chat-message-actions';
import type { LearningChatMessagePlugin } from '@/views/learning-chat/message/types';

export const actionsMessagePlugin: LearningChatMessagePlugin = {
  id: 'assistant-actions',
  matches: (message) =>
    (!message.status || message.status === 'complete') &&
    Boolean(message.actions),
  order: 100,
  render: (message, { labels, onMessageAction }) => (
    <ChatMessageActions>
      <ChatMessageActions.Copy
        aria-label={labels.copy}
        isDisabled={!onMessageAction}
        tooltip={labels.copy}
        onPress={() => onMessageAction?.(message, 'copy')}
      />
      {message.actions === 'full' ? (
        <>
          <ChatMessageActions.ThumbsUp
            aria-label={labels.thumbsUp}
            isDisabled={!onMessageAction}
            tooltip={labels.thumbsUp}
            onPress={() => onMessageAction?.(message, 'thumbs-up')}
          />
          <ChatMessageActions.ThumbsDown
            aria-label={labels.thumbsDown}
            isDisabled={!onMessageAction}
            tooltip={labels.thumbsDown}
            onPress={() => onMessageAction?.(message, 'thumbs-down')}
          />
          <ChatMessageActions.Regenerate
            aria-label={labels.regenerate}
            isDisabled={!onMessageAction}
            tooltip={labels.regenerate}
            onPress={() => onMessageAction?.(message, 'regenerate')}
          />
        </>
      ) : null}
      <ChatMessageActions.Menu
        aria-label={labels.menu}
        isDisabled={!onMessageAction}
        tooltip={labels.menu}
        onPress={() => onMessageAction?.(message, 'menu')}
      />
    </ChatMessageActions>
  ),
  role: 'assistant',
};
