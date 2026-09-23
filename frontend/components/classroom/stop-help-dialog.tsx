'use client';

import { useTranslations } from 'next-intl';

type Props = {
  open: boolean;
  mode: 'stop_then_help' | 'race_finished';
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
};

/**
 * IX-C2 single path: one explanation layer (not triple dialogs).
 * Primary =「停止并求助」or race「仍要求助」; Ghost cancel returns to prior state.
 */
export function StopHelpDialog({
  open,
  mode,
  busy = false,
  onConfirm,
  onCancel,
}: Props) {
  const t = useTranslations('classroom');
  if (!open) {
    return null;
  }

  const title =
    mode === 'race_finished' ? t('helpRaceTitle') : t('helpStopGuideTitle');
  const primary =
    mode === 'race_finished' ? t('helpRaceConfirm') : t('helpStopAndAsk');

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/30 p-4 sm:items-center"
      role="dialog"
      aria-modal="true"
      aria-labelledby="stop-help-title"
    >
      <div className="la-card-lg w-full max-w-md bg-[var(--background)] shadow-lg">
        <h2 id="stop-help-title" className="text-lg font-medium">
          {title}
        </h2>
        <p className="mt-2 text-sm text-[var(--muted)]">
          {mode === 'race_finished'
            ? t('helpRaceBody')
            : t('helpStopGuideBody')}
        </p>
        <div className="mt-6 flex flex-wrap gap-2">
          <button
            type="button"
            className="la-btn disabled:opacity-50"
            disabled={busy}
            onClick={onConfirm}
          >
            {busy ? t('helping') : primary}
          </button>
          <button
            type="button"
            className="la-btn-secondary disabled:opacity-50"
            disabled={busy}
            onClick={onCancel}
          >
            {t('helpStopCancel')}
          </button>
        </div>
      </div>
    </div>
  );
}
