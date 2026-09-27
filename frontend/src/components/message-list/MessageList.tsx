'use client';

import { useEffect, useState } from 'react';
import { useTranslations } from 'next-intl';
import { ChatConversation } from '@/components/chat-conversation';
import { ChatLoader } from '@/components/chat-loader';
import { ChatMessage } from '@/components/chat-message';
import { StreamFailure } from '@/components/live-text';
import { Markdown, StreamMarkdown } from '@/components/markdown';
import type { ReplyDraft } from '@/lib/classroom/reply-draft';
import type {
  ClassroomChatMessage,
  ContextMeta,
} from '@/lib/schemas/classroom';
import { Button, Chip, Disclosure } from '@heroui/react';

const CITATION_PREVIEW_LIMIT = 3;

type Props = {
  messages: ClassroomChatMessage[];
  turnPending?: boolean;
  draftReply?: ReplyDraft | null;
  onDraftFinished?: (runId: string, messageId: string) => void;
  emptyLabel?: string;
  onRetryTurn?: (text: string) => void;
};

function CitationBlock({ meta }: { meta: ContextMeta }) {
  const t = useTranslations('classroom');
  const [showAll, setShowAll] = useState(false);
  const previews = meta.reference_preview ?? [];
  if (previews.length === 0) {
    return null;
  }
  const visible = showAll
    ? previews
    : previews.slice(0, CITATION_PREVIEW_LIMIT);
  const hasMore = previews.length > CITATION_PREVIEW_LIMIT;

  return (
    <Disclosure>
      <Disclosure.Heading>
        <Button slot="trigger" size="sm" variant="ghost">
          {t('citationLabel')}
          <Disclosure.Indicator />
        </Button>
      </Disclosure.Heading>
      <Disclosure.Content>
        <Disclosure.Body className="grid gap-2">
          {visible.map((item, index) => (
            <div
              key={`${item.role}-${index}`}
              className="border-s-2 border-border ps-3"
            >
              <p className="text-sm">{item.text_preview}</p>
              <p className="mt-0.5 text-xs text-muted">
                {item.role === 'user'
                  ? t('citationRoleUser')
                  : t('citationRoleAssistant')}
              </p>
            </div>
          ))}
          {hasMore && !showAll ? (
            <Button size="sm" variant="ghost" onPress={() => setShowAll(true)}>
              {t('citationShowAll')}
            </Button>
          ) : null}
        </Disclosure.Body>
      </Disclosure.Content>
    </Disclosure>
  );
}

export function MessageList({
  messages,
  turnPending = false,
  draftReply = null,
  onDraftFinished,
  emptyLabel,
  onRetryTurn,
}: Props) {
  const t = useTranslations('classroom');
  const committedVisible = Boolean(
    draftReply?.completed &&
    draftReply.revealed &&
    messages.some(
      (message) =>
        message.role === 'assistant' && message.runId === draftReply.runId
    )
  );
  const showDraft = draftReply !== null && !committedVisible;
  const visibleMessages = showDraft
    ? messages.filter(
        (message) =>
          message.role !== 'assistant' || message.runId !== draftReply.runId
      )
    : messages;

  useEffect(() => {
    if (draftReply?.completed && !draftReply.revealed) {
      onDraftFinished?.(draftReply.runId, draftReply.messageId);
    }
  }, [draftReply, onDraftFinished]);

  const empty = visibleMessages.length === 0 && !turnPending && !showDraft;

  return (
    <ChatConversation
      aria-label={t('messagesRegion')}
      className="min-h-80"
      initial="instant"
      resize="instant"
    >
      <ChatConversation.Content>
        {empty ? (
          <p className="py-10 text-center text-sm text-muted" role="status">
            {emptyLabel ?? t('messagesEmpty')}
          </p>
        ) : null}
        {visibleMessages.map((msg) => (
          <MessageRow key={msg.id} message={msg} onRetryTurn={onRetryTurn} />
        ))}
        {showDraft ? (
          <ChatMessage.Assistant>
            <ChatMessage.Avatar alt={t('teacher')} />
            <ChatMessage.Bubble>
              <ChatMessage.Body>
                <ChatMessage.Content>
                  {draftReply.text ? (
                    <StreamMarkdown
                      caret="block"
                      isStreaming={!draftReply.completed}
                    >
                      {draftReply.text}
                    </StreamMarkdown>
                  ) : (
                    <ChatLoader.Dots />
                  )}
                </ChatMessage.Content>
              </ChatMessage.Body>
            </ChatMessage.Bubble>
          </ChatMessage.Assistant>
        ) : turnPending ? (
          <ChatMessage.Assistant>
            <ChatMessage.Avatar alt={t('teacher')} />
            <ChatMessage.Bubble>
              <ChatMessage.Body>
                <ChatMessage.Content>
                  <ChatLoader.Dots />
                </ChatMessage.Content>
              </ChatMessage.Body>
            </ChatMessage.Bubble>
          </ChatMessage.Assistant>
        ) : null}
        <ChatConversation.ScrollAnchor />
      </ChatConversation.Content>
      <ChatConversation.ScrollButton />
    </ChatConversation>
  );
}

function MessageRow({
  message,
  onRetryTurn,
}: {
  message: ClassroomChatMessage;
  onRetryTurn?: (text: string) => void;
}) {
  const t = useTranslations('classroom');
  const showB2 = Boolean(
    message.role === 'assistant' && message.contextMeta?.context_used
  );
  const showB3 = Boolean(
    message.role === 'assistant' &&
    (message.contextMeta?.reference_preview?.length ?? 0) > 0
  );

  if (message.turnError) {
    return (
      <ChatMessage.Assistant>
        <ChatMessage.Avatar alt={t('teacher')} />
        <ChatMessage.Bubble>
          <ChatMessage.Body>
            <ChatMessage.Content>
              {message.retryText && onRetryTurn ? (
                <StreamFailure
                  onRetry={() => onRetryTurn(message.retryText!)}
                />
              ) : (
                <p>{t('turnFailed')}</p>
              )}
            </ChatMessage.Content>
          </ChatMessage.Body>
        </ChatMessage.Bubble>
      </ChatMessage.Assistant>
    );
  }

  if (message.role === 'notice') {
    const kindLabel =
      message.noticeKind === 't05_a'
        ? t('noticeT05A')
        : message.noticeKind === 't05_b'
          ? t('noticeT05B')
          : message.noticeKind === 'limited_help'
            ? t('noticeLimitedHelp')
            : t('noticeGeneric');
    return (
      <div role="status">
        <Chip size="sm" variant="soft">
          {kindLabel}
        </Chip>
        <p className="mt-1 text-sm leading-relaxed whitespace-pre-wrap">
          {message.text}
        </p>
      </div>
    );
  }

  if (message.role === 'user') {
    return (
      <ChatMessage.User>
        <ChatMessage.Bubble>
          <ChatMessage.Body>
            <ChatMessage.Content>{message.text}</ChatMessage.Content>
          </ChatMessage.Body>
        </ChatMessage.Bubble>
      </ChatMessage.User>
    );
  }

  return (
    <ChatMessage.Assistant>
      <ChatMessage.Avatar
        alt={message.role === 'system' ? t('system') : t('teacher')}
      />
      <ChatMessage.Bubble>
        <ChatMessage.Body>
          <ChatMessage.Content>
            <Markdown>{message.text}</Markdown>
            {showB2 ? (
              <Chip className="mt-2" size="sm" variant="soft">
                {t('contextUsed')}
              </Chip>
            ) : null}
            {showB3 && message.contextMeta ? (
              <CitationBlock meta={message.contextMeta} />
            ) : null}
          </ChatMessage.Content>
        </ChatMessage.Body>
      </ChatMessage.Bubble>
    </ChatMessage.Assistant>
  );
}
