'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import type {
  ClassroomChatMessage,
  ContextMeta,
} from '@/lib/schemas/classroom';

const CITATION_PREVIEW_LIMIT = 3;

type Props = {
  messages: ClassroomChatMessage[];
  turnPending?: boolean;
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
  emptyLabel,
  onRetryTurn,
}: Props) {
  const t = useTranslations('classroom');

  if (messages.length === 0 && !turnPending) {
    return (
      <div
        className="rounded-3xl bg-white p-8 text-center text-[var(--muted)] shadow-sm"
        role="status"
      >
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
        const showB2 = Boolean(
          msg.role === 'assistant' && msg.contextMeta?.context_used
        );
        const showB3 = Boolean(
          msg.role === 'assistant' &&
          (msg.contextMeta?.reference_preview?.length ?? 0) > 0
        );

        if (msg.turnError) {
          return (
            <li key={msg.id} className="mr-8" role="alert">
              <div className="rounded-3xl bg-red-50 px-4 py-3 text-red-800 shadow-sm">
                <p className="text-xs opacity-70">{t('teacher')}</p>
                <p className="mt-1">{t('turnFailed')}</p>
                {msg.retryText && onRetryTurn ? (
                  <button
                    type="button"
                    className="mt-3 min-h-11 rounded-full border border-black/15 px-5 py-2 text-sm text-[var(--foreground)]"
                    onClick={() => onRetryTurn(msg.retryText!)}
                  >
                    {t('turnRetry')}
                  </button>
                ) : null}
              </div>
            </li>
          );
        }

        return (
          <li
            key={msg.id}
            className={`rounded-3xl px-4 py-3 shadow-sm ${
              isUser
                ? 'ml-8 bg-[var(--accent)] text-white'
                : isSystem
                  ? 'bg-amber-50 text-amber-950'
                  : 'mr-8 bg-white'
            }`}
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
      {turnPending ? (
        <li
          className="mr-8 rounded-3xl bg-black/5 px-4 py-3 shadow-sm"
          aria-busy="true"
          role="status"
        >
          <p className="text-xs text-[var(--muted)]">{t('teacher')}</p>
          <p className="mt-2 h-3 w-2/3 animate-pulse rounded bg-black/10" />
          <p className="mt-2 text-sm text-[var(--muted)]">{t('turnLoading')}</p>
        </li>
      ) : null}
    </ul>
  );
}
