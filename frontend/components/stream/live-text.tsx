'use client';

import { useTranslations } from 'next-intl';

export function LiveText({ text, active }: { text: string; active: boolean }) {
  const t = useTranslations('stream');
  return (
    <div aria-busy={active || undefined}>
      {active ? (
        <p className="mb-2 text-sm text-[var(--slate)]">{t('generating')}</p>
      ) : null}
      <p className="text-base leading-normal whitespace-pre-wrap text-[var(--ink)]">
        {text}
        {active ? <span className="la-caret" aria-hidden="true" /> : null}
      </p>
    </div>
  );
}

export function StreamFailure({ onRetry }: { onRetry: () => void }) {
  const t = useTranslations('stream');
  return (
    <div role="alert">
      <p className="text-base text-[var(--ink)]">{t('failed')}</p>
      <button type="button" className="la-btn-secondary mt-3" onClick={onRetry}>
        {t('retry')}
      </button>
    </div>
  );
}
