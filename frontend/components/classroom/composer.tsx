'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import type { ComposerCapabilities } from '@/lib/classroom/session-store';

type Props = {
  capabilities: ComposerCapabilities;
  submitting?: boolean;
  helping?: boolean;
  stopping?: boolean;
  onSubmit: (message: string) => Promise<boolean>;
  onHelp: () => void;
  onStop: () => void;
};

export function ClassroomComposer({
  capabilities,
  submitting = false,
  helping = false,
  stopping = false,
  onSubmit,
  onHelp,
  onStop,
}: Props) {
  const t = useTranslations('classroom');
  const [draft, setDraft] = useState('');

  const sendBlocked = !capabilities.canSend || submitting || helping;
  const helpBlocked =
    (!capabilities.canHelp && !capabilities.helpGuidesStop) ||
    helping ||
    submitting ||
    stopping;
  const showStop = capabilities.stopLabel !== 'hidden';

  const sendReason =
    capabilities.sendDisabledReason === 'approval'
      ? t('sendDisabledApproval')
      : capabilities.sendDisabledReason === 'active' ||
          capabilities.sendDisabledReason === 'recovering'
        ? t('sendDisabledActive')
        : capabilities.sendDisabledReason === 'restoring'
          ? t('restoring')
          : null;

  const handleSubmit = async (e: React.SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || sendBlocked) {
      return;
    }
    if (await onSubmit(text)) {
      setDraft('');
    }
  };

  return (
    <div className="la-card-lg">
      {capabilities.statusPillKey ? (
        <p
          className="mb-3 inline-flex rounded-full bg-[var(--accent)]/10 px-2.5 py-0.5 text-sm text-[var(--muted)]"
          role="status"
        >
          {t(`statusPill.${capabilities.statusPillKey}`)}
        </p>
      ) : null}
      <form
        onSubmit={(event) => void handleSubmit(event)}
        className="flex flex-col gap-3"
      >
        <label className="sr-only" htmlFor="classroom-input">
          {t('inputLabel')}
        </label>
        <textarea
          id="classroom-input"
          rows={3}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          disabled={sendBlocked}
          placeholder={t('inputPlaceholder')}
          className="la-input mt-0 resize-y disabled:opacity-50"
          aria-describedby={sendReason ? 'composer-send-reason' : undefined}
        />
        {sendReason ? (
          <p id="composer-send-reason" className="text-sm text-[var(--muted)]">
            {sendReason}
          </p>
        ) : null}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="submit"
            disabled={sendBlocked || !draft.trim()}
            className="la-btn disabled:opacity-50"
          >
            {submitting ? t('sending') : t('send')}
          </button>
          <button
            type="button"
            disabled={helpBlocked}
            onClick={onHelp}
            title={
              capabilities.helpGuidesStop ? t('helpNeedsStopHint') : undefined
            }
            className="la-btn-secondary disabled:opacity-50"
          >
            {helping ? t('helping') : t('help')}
          </button>
          {showStop ? (
            <button
              type="button"
              disabled={stopping || capabilities.stopLabel === 'stopping'}
              onClick={onStop}
              className="la-btn-secondary disabled:opacity-50"
            >
              {capabilities.stopLabel === 'stopping' || stopping
                ? t('stopping')
                : t('stop')}
            </button>
          ) : null}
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
