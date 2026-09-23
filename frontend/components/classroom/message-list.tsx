'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { LiveText, StreamFailure } from '@/components/stream/live-text';
import type {
  ClassroomChatMessage,
  ContextMeta,
} from '@/lib/schemas/classroom';

const CITATION_PREVIEW_LIMIT = 3;

type Props = {
  messages: ClassroomChatMessage[];
  turnPending?: boolean;
  draftReply?: string | null;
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
    <details className="mt-2 rounded-2xl border border-black/8 bg-[var(--background)] px-3 py-1">
      <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 text-xs text-[var(--muted)] outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] [&::-webkit-details-marker]:hidden">
        <span>{t('citationLabel')}</span>
        <span>{t('citationToggle')}</span>
      </summary>
      <div className="space-y-2 pb-2 text-sm text-[var(--foreground)]">
        {visible.map((item, index) => (
          <div
            key={`${item.role}-${index}`}
            className="border-l-2 border-black/15 pl-3"
          >
            <p>{item.text_preview}</p>
            <p className="mt-0.5 text-xs text-[var(--muted)]">
              {item.role === 'user'
                ? t('citationRoleUser')
                : t('citationRoleAssistant')}
            </p>
          </div>
        ))}
        {hasMore && !showAll ? (
          <button
            type="button"
            className="text-sm text-[var(--muted)] underline-offset-2 hover:underline"
            onClick={() => setShowAll(true)}
          >
            {t('citationShowAll')}
          </button>
        ) : null}
      </div>
    </details>
  );
}

export function MessageList({
  messages,
  turnPending = false,
  draftReply = null,
  emptyLabel,
  onRetryTurn,
}: Props) {
  const t = useTranslations('classroom');

  if (messages.length === 0 && !turnPending) {
    return (
      <div className="la-card-lg text-center text-[var(--slate)]" role="status">
        {emptyLabel ?? t('messagesEmpty')}
      </div>
    );
  }

  return (
    <ul
      className="flex flex-col gap-3"
      aria-label={t('messagesRegion')}
      aria-live="polite"
    >
      {messages.map((msg) => {
        const isUser = msg.role === 'user';
        const isSystem = msg.role === 'system';
        const isNotice = msg.role === 'notice';
        const showB2 = Boolean(
          msg.role === 'assistant' && msg.contextMeta?.context_used
        );
        const showB3 = Boolean(
          msg.role === 'assistant' &&
          (msg.contextMeta?.reference_preview?.length ?? 0) > 0
        );

        if (msg.turnError) {
          return (
            <li key={msg.id} className="la-bubble-assistant">
              {msg.retryText && onRetryTurn ? (
                <StreamFailure onRetry={() => onRetryTurn(msg.retryText!)} />
              ) : (
                <p>{t('turnFailed')}</p>
              )}
            </li>
          );
        }

        if (isNotice) {
          const kindLabel =
            msg.noticeKind === 't05_a'
              ? t('noticeT05A')
              : msg.noticeKind === 't05_b'
                ? t('noticeT05B')
                : msg.noticeKind === 'limited_help'
                  ? t('noticeLimitedHelp')
                  : t('noticeGeneric');
          return (
            <li
              key={msg.id}
              className="rounded-2xl border border-black/10 bg-[var(--accent)]/5 px-4 py-3"
              role="status"
            >
              <p className="text-xs font-medium text-[var(--muted)]">
                {kindLabel}
              </p>
              <p className="mt-1 text-sm leading-relaxed whitespace-pre-wrap">
                {msg.text}
              </p>
            </li>
          );
        }

        return (
          <li
            key={msg.id}
            className={
              isUser
                ? 'la-bubble-user'
                : isSystem
                  ? 'la-bubble-system'
                  : 'la-bubble-assistant'
            }
          >
            <p className="text-xs opacity-70">
              {isUser ? t('you') : isSystem ? t('system') : t('teacher')}
            </p>
            <p className="mt-1 leading-relaxed whitespace-pre-wrap">
              {msg.text}
            </p>
            {showB2 ? (
              <p className="mt-2 inline-flex rounded-full bg-[var(--accent)]/10 px-2.5 py-0.5 text-sm text-[var(--muted)]">
                {t('contextUsed')}
              </p>
            ) : null}
            {showB3 && msg.contextMeta ? (
              <CitationBlock meta={msg.contextMeta} />
            ) : null}
          </li>
        );
      })}
      {draftReply !== null ? (
        <li className="la-bubble-assistant" aria-busy="true">
          <p className="mb-1 text-xs text-[var(--slate)]">{t('teacher')}</p>
          <LiveText text={draftReply} active />
        </li>
      ) : turnPending ? (
        <li className="la-bubble-assistant" aria-busy="true" role="status">
          <LiveText text="" active />
        </li>
      ) : null}
    </ul>
  );
}
