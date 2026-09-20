'use client';

import { useTranslations } from 'next-intl';
import {
  type LearningProgress,
  learningProgressNodeLabel,
} from '@/lib/schemas/classroom';

type Props = {
  progress: LearningProgress | null | undefined;
};

/** N-04 GoalDetail progress block — same projection as TeacherPanel. */
export function LearningProgressCard({ progress }: Props) {
  const t = useTranslations('goals');
  const where = learningProgressNodeLabel(progress);

  return (
    <section
      className="mt-8 border-t border-[var(--bone)] pt-6"
      aria-labelledby="learning-progress-heading"
    >
      <h2 id="learning-progress-heading" className="text-base font-medium">
        {t('learningProgressTitle')}
      </h2>

      {!progress ? (
        <p className="mt-3 text-sm text-[var(--muted)]">
          {t('learningProgressNotStarted')}
        </p>
      ) : (
        <dl className="mt-4 grid gap-3">
          <div>
            <dt className="text-xs text-[var(--muted)]">
              {t('learningProgressWhere')}
            </dt>
            <dd className="mt-1 text-sm text-[var(--foreground)]">
              {where ?? '—'}
            </dd>
          </div>
          <div className="flex items-baseline justify-between gap-3">
            <dt className="text-xs text-[var(--muted)]">
              {t('learningProgressCompleted')}
            </dt>
            <dd className="text-sm text-[var(--foreground)] tabular-nums">
              {t('learningProgressCount', {
                completed: progress.completed_count,
                total: progress.total_count,
              })}
            </dd>
          </div>
        </dl>
      )}
    </section>
  );
}
