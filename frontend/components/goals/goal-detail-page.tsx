'use client';

import { useCallback, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { DiagnosticPanel } from '@/components/goals/diagnostic-panel';
import { LearningProgressCard } from '@/components/goals/learning-progress-card';
import { PlanPanel } from '@/components/goals/plan-panel';
import { ProjectPanel } from '@/components/goals/project-panel';
import { Link, usePathname } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import { useGoalQuery, useMeQuery } from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import {
  canEnterClassroom,
  type GoalStatus,
  type GoalUiPhase,
  goalUiPhase,
} from '@/lib/schemas/goals';

type Props = {
  goalId: string;
};

export function GoalDetailPage({ goalId }: Props) {
  const t = useTranslations('goals');
  const tGate = useTranslations('gate');
  const apiErrorMessage = useApiErrorMessage();
  const pathname = usePathname();
  const [phaseOverride, setPhaseOverride] = useState<GoalUiPhase | null>(null);

  const statusLabel = useCallback(
    (status: GoalStatus) =>
      t.has(`status.${status}`)
        ? t(`status.${status}` as 'status.draft')
        : status,
    [t]
  );

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const goalQuery = useGoalQuery(goalId, authenticated);

  const onLeaveDiagnostic = useCallback(
    (status: string) => {
      setPhaseOverride(goalUiPhase(status as GoalStatus));
      void goalQuery.refetch();
    },
    [goalQuery]
  );

  const onConfirmed = useCallback(() => {
    setPhaseOverride('active');
    void goalQuery.refetch();
  }, [goalQuery]);

  if (meQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(meQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void meQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="py-12">
        <Link href="/goals" className="text-sm text-[var(--accent)]">
          ← {t('backToList')}
        </Link>
        <h1 className="mt-6 text-4xl">{tGate('goalsTitle')}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {tGate('goalsBody')}
        </p>
        <AuthGateActions returnPath={pathname} showHomeLink className="mt-8" />
      </section>
    );
  }

  if (goalQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  if (goalQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <Link href="/goals" className="text-sm text-[var(--accent)]">
          ← {t('backToList')}
        </Link>
        <p className="mt-6 text-red-800">
          {apiErrorMessage(goalQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void goalQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  const goal = goalQuery.data;
  if (!goal) {
    return null;
  }

  const phase = phaseOverride ?? goalUiPhase(goal.status);
  const showPlan =
    phase === 'generating' ||
    phase === 'generation_failed' ||
    phase === 'confirm';

  return (
    <section className="py-12">
      <Link href="/goals" className="text-sm text-[var(--accent)]">
        ← {t('backToList')}
      </Link>

      <div className="mt-6 flex flex-wrap items-start justify-between gap-3">
        <h1 className="max-w-3xl text-3xl leading-tight md:text-4xl">
          {goal.raw_text}
        </h1>
        <span className="rounded-full bg-white px-3 py-1 text-sm text-[var(--muted)] shadow-sm">
          {statusLabel(goal.status)}
        </span>
      </div>

      <div className="mt-8">
        {phase !== 'active' ? (
          <div
            className="mb-6 rounded-3xl bg-white p-6 shadow-sm"
            role="status"
          >
            <h2 className="text-xl">{t('confirmSaveFirst')}</h2>
            <p className="mt-2 text-[var(--muted)]">
              {t('confirmSaveFirstBody')}
            </p>
          </div>
        ) : null}

        {phase === 'diagnostic' ? (
          <DiagnosticPanel
            goalId={goal.id}
            openingText={goal.raw_text}
            enabled
            onLeaveDiagnostic={onLeaveDiagnostic}
          />
        ) : null}

        {showPlan ? (
          <PlanPanel goalId={goal.id} enabled onConfirmed={onConfirmed} />
        ) : null}

        {phase === 'active' ? (
          <div className="grid gap-6">
            <div className="rounded-3xl bg-white p-6 shadow-sm">
              <h2 className="text-2xl">{t('phaseActive')}</h2>
              <p className="mt-3 text-[var(--muted)]">{t('planConfirmed')}</p>
              <p className="mt-2 text-sm text-[var(--muted)]">
                {t('classroomHint')}
              </p>
              {canEnterClassroom(goal.status) ? (
                <Link
                  href={`/goals/${goal.id}/classroom`}
                  className="mt-6 inline-block rounded-full bg-[var(--accent)] px-5 py-3 text-white"
                >
                  {t('enterClassroom')}
                </Link>
              ) : null}
            </div>
            <LearningProgressCard progress={goal.learning_progress} />
            <ProjectPanel
              goalId={goal.id}
              enabled={canEnterClassroom(goal.status)}
            />
          </div>
        ) : null}

        {phase === 'other' ? (
          <div className="rounded-3xl bg-white p-6 shadow-sm">
            <p className="text-[var(--muted)]">{t('noSeparateClarify')}</p>
            <p className="mt-2 text-sm text-[var(--muted)]">
              {t('otherStatus')}
            </p>
          </div>
        ) : null}
      </div>
    </section>
  );
}
