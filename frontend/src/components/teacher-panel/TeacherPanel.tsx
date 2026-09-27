'use client';

import { useTranslations } from 'next-intl';
import {
  type ClassroomPhase,
  isPrimaryClassroomPhase,
  type LearningProgress,
  learningProgressNodeLabel,
  normalizeIntensity,
} from '@/lib/schemas/classroom';

type Props = {
  phase: ClassroomPhase;
  intensity: string | null | undefined;
  scriptLevel: string | null | undefined;
  currentNodeId: string | null | undefined;
  helpPendingRetest?: boolean | null;
  learningProgress?: LearningProgress | null;
  /** DEV-only B4 payload; must be null/undefined in production builds. */
  debugContext?: Record<string, unknown> | null;
};

const isDevBuild = process.env.NODE_ENV === 'development';

export function TeacherPanel({
  phase,
  intensity,
  scriptLevel,
  currentNodeId,
  helpPendingRetest,
  learningProgress,
  debugContext,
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

  const nodeDisplay = learningProgressNodeLabel(
    learningProgress,
    currentNodeId
  );
  const showDevDebug = isDevBuild && debugContext != null;

  return (
    <aside
      className="flex flex-col gap-4 rounded-3xl border border-border bg-surface p-6"
      aria-label={t('teacherRegion')}
    >
      <div className="flex items-center gap-4">
        <div
          className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-accent/15 text-2xl text-accent"
          aria-hidden
        >
          {brand('brand').slice(0, 1)}
        </div>
        <div>
          <h2 className="text-xl">{t('teacherTitle')}</h2>
          <p className="mt-1 text-sm text-muted">{t('teacherHint')}</p>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div>
          <dt className="text-xs text-muted">{t('phaseLabel')}</dt>
          <dd className="mt-1 text-sm text-foreground">{phaseText}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">{t('intensityLabel')}</dt>
          <dd className="mt-1 text-sm text-foreground">{intensityText}</dd>
        </div>
        {scriptLevel ? (
          <div>
            <dt className="text-xs text-muted">{t('scriptLevelLabel')}</dt>
            <dd className="mt-1 text-sm text-foreground">{scriptLevel}</dd>
          </div>
        ) : null}
        {nodeDisplay ? (
          <div>
            <dt className="text-xs text-muted">
              {learningProgress ? t('learnedWhereLabel') : t('nodeLabel')}
            </dt>
            <dd
              className="mt-1 truncate text-sm text-foreground"
              title={nodeDisplay}
            >
              {nodeDisplay}
            </dd>
          </div>
        ) : null}
      </dl>

      {learningProgress ? (
        <div className="flex items-baseline justify-between gap-3">
          <span className="text-xs text-muted">{t('completedLabel')}</span>
          <span className="text-sm text-foreground tabular-nums">
            {t('completedCount', {
              completed: learningProgress.completed_count,
              total: learningProgress.total_count,
            })}
          </span>
        </div>
      ) : null}

      {helpPendingRetest ? (
        <p className="rounded-2xl bg-accent/10 px-3 py-2 text-sm" role="status">
          {t('helpPendingHint')}
        </p>
      ) : null}

      {showDevDebug ? (
        <details className="mt-auto border-t border-black/8 pt-3">
          <summary className="cursor-pointer font-mono text-xs text-muted outline-none focus-visible:ring-2 focus-visible:ring-accent">
            {t('devDebugLabel')} · {t('devDebugExpand')}
          </summary>
          <pre className="mt-2 max-h-40 overflow-auto rounded-xl bg-background p-2 font-mono text-[10px] leading-relaxed text-muted">
            {JSON.stringify(debugContext, null, 2)}
          </pre>
        </details>
      ) : null}
    </aside>
  );
}
