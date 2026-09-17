'use client';

import { useTranslations } from 'next-intl';
import {
  type ClassroomPhase,
  isPrimaryClassroomPhase,
  normalizeIntensity,
} from '@/lib/schemas/classroom';

type Props = {
  phase: ClassroomPhase;
  intensity: string | null | undefined;
  scriptLevel: string | null | undefined;
  currentNodeId: string | null | undefined;
  helpPendingRetest?: boolean | null;
};

export function TeacherPanel({
  phase,
  intensity,
  scriptLevel,
  currentNodeId,
  helpPendingRetest,
}: Props) {
  const t = useTranslations('classroom');
  const brand = useTranslations();
  const normalized = normalizeIntensity(intensity);

  const phaseText = isPrimaryClassroomPhase(phase)
    ? t(`phase.${phase}` as 'phase.TEACHING')
    : t('phaseOther', { phase });

  const intensityText = normalized
    ? t(`intensity.${normalized}` as 'intensity.explain')
    : t('intensityUnknown');

  return (
    <aside
      className="flex flex-col gap-4 rounded-3xl bg-white p-6 shadow-sm"
      aria-label={t('teacherRegion')}
    >
      <div className="flex items-center gap-4">
        <div
          className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-[var(--accent)]/15 text-2xl text-[var(--accent)]"
          aria-hidden
        >
          {brand('brand').slice(0, 1)}
        </div>
        <div>
          <h2 className="text-xl">{t('teacherTitle')}</h2>
          <p className="mt-1 text-sm text-[var(--muted)]">{t('teacherHint')}</p>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div>
          <dt className="text-[var(--muted)]">{t('phaseLabel')}</dt>
          <dd className="mt-1 font-medium">{phaseText}</dd>
        </div>
        <div>
          <dt className="text-[var(--muted)]">{t('intensityLabel')}</dt>
          <dd className="mt-1 font-medium">{intensityText}</dd>
        </div>
        {scriptLevel ? (
          <div>
            <dt className="text-[var(--muted)]">{t('scriptLevelLabel')}</dt>
            <dd className="mt-1 font-medium">{scriptLevel}</dd>
          </div>
        ) : null}
        {currentNodeId ? (
          <div>
            <dt className="text-[var(--muted)]">{t('nodeLabel')}</dt>
            <dd className="mt-1 truncate font-medium" title={currentNodeId}>
              {currentNodeId}
            </dd>
          </div>
        ) : null}
      </dl>

      {helpPendingRetest ? (
        <p
          className="rounded-2xl bg-[var(--accent)]/10 px-3 py-2 text-sm"
          role="status"
        >
          {t('helpPendingHint')}
        </p>
      ) : null}
    </aside>
  );
}
