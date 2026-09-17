'use client';

import { useState } from 'react';
import { copy } from '@/lib/i18n';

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
    <div className="rounded-3xl bg-white p-4 shadow-sm">
      <form onSubmit={handleSubmit} className="flex flex-col gap-3">
        <label className="sr-only" htmlFor="classroom-input">
          {copy.classroom.inputLabel}
        </label>
        <textarea
          id="classroom-input"
          rows={3}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          disabled={busy}
          placeholder={copy.classroom.inputPlaceholder}
          className="w-full resize-y rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)] disabled:opacity-50"
        />
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="submit"
            disabled={busy || !draft.trim()}
            className="rounded-full bg-[var(--accent)] px-5 py-2.5 text-white disabled:opacity-50"
          >
            {submitting ? copy.classroom.sending : copy.classroom.send}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={onHelp}
            className="rounded-full border border-black/15 px-5 py-2.5 disabled:opacity-50"
          >
            {helping ? copy.classroom.helping : copy.classroom.help}
          </button>
          <button
            type="button"
            disabled
            title={copy.classroom.voiceComingSoon}
            aria-disabled="true"
            className="rounded-full border border-dashed border-black/20 px-5 py-2.5 text-[var(--muted)] opacity-70"
          >
            {copy.classroom.voice}（{copy.classroom.voiceComingSoon}）
          </button>
        </div>
      </form>
    </div>
  );
}
