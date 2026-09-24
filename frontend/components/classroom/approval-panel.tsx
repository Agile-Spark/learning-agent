'use client';

import { useTranslations } from 'next-intl';
import type { ClassroomV2Approval } from '@/lib/schemas/classroom-v2';

type Props = {
  approval: ClassroomV2Approval;
  busy?: boolean;
  onDecide: (decision: 'approve' | 'reject') => void;
};

export function ApprovalPanel({ approval, busy = false, onDecide }: Props) {
  const t = useTranslations('classroom');
  const terminal = approval.status !== 'pending';
  return (
    <section
      className="la-card-lg border border-[var(--accent)]/30"
      aria-label={t('approvalRegion')}
    >
      <h2 className="font-semibold">{t('approvalTitle')}</h2>
      <p className="mt-2 text-sm text-[var(--muted)]">{t('approvalBody')}</p>
      <p className="mt-2 font-mono text-xs break-all text-[var(--muted)]">
        {t('approvalHash', { hash: approval.snapshot_hash })}
      </p>
      <p className="mt-2 text-sm" role="status">
        {t(`approvalStatus.${approval.status}` as 'approvalStatus.pending')}
      </p>
      {terminal ? null : (
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            className="la-btn"
            disabled={busy}
            onClick={() => onDecide('approve')}
          >
            {t('approvalApprove')}
          </button>
          <button
            type="button"
            className="la-btn-secondary"
            disabled={busy}
            onClick={() => onDecide('reject')}
          >
            {t('approvalReject')}
          </button>
        </div>
      )}
    </section>
  );
}
