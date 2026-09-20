'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';

type Props = {
  disabled?: boolean;
  submitting?: boolean;
  helping?: boolean;
  onSubmit: (message: string) => void;
  onHelp: () => void;
};

export function ClassroomComposer({
  disabled = false,
  submitting = false,
  helping = false,
  onSubmit,
  onHelp,
}: Props) {
  const t = useTranslations('classroom');
  const [draft, setDraft] = useState('');
  const busy = disabled || submitting || helping;

  const handleSubmit = (e: React.SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || busy) {
      return;
    }
    onSubmit(text);
    setDraft('');
  };

  return (
    <div className="la-card-lg">
      <form onSubmit={handleSubmit} className="flex flex-col gap-3">
        <label className="sr-only" htmlFor="classroom-input">
          {t('inputLabel')}
        </label>
        <textarea
          id="classroom-input"
          rows={3}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          disabled={busy}
          placeholder={t('inputPlaceholder')}
          className="la-input mt-0 resize-y disabled:opacity-50"
        />
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="submit"
            disabled={busy || !draft.trim()}
            className="la-btn disabled:opacity-50"
          >
            {submitting ? t('sending') : t('send')}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={onHelp}
            className="la-btn-secondary disabled:opacity-50"
          >
            {helping ? t('helping') : t('help')}
          </button>
          <button
            type="button"
            disabled
            title={t('voiceComingSoon')}
            aria-disabled="true"
            className="rounded-full border border-dashed border-black/20 px-5 py-2.5 text-[var(--muted)] opacity-70"
          >
            {t('voiceWithSoon')}
          </button>
        </div>
      </form>
    </div>
  );
}
