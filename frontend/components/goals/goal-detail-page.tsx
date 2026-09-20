'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { DiagnosticPanel } from '@/components/goals/diagnostic-panel';
import { LearningProgressCard } from '@/components/goals/learning-progress-card';
import { PlanPanel } from '@/components/goals/plan-panel';
import { ProjectPanel } from '@/components/goals/project-panel';
import { Link, usePathname } from '@/i18n/navigation';
import { createStreamFields, type StreamFields } from '@/lib/api/stream';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useFinishDiagnosticMutation,
  useGoalQuery,
  useMeQuery,
} from '@/lib/query/hooks';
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
  const [livePlan, setLivePlan] = useState<StreamFields | null>(null);
  const [finishError, setFinishError] = useState<string | null>(null);
  const finishMutation = useFinishDiagnosticMutation(goalId);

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

  const finishAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      finishAbortRef.current?.abort();
    };
  }, []);

  const beginFinish = useCallback(() => {
    setFinishError(null);
    setLivePlan(createStreamFields());
    setPhaseOverride('generating');
    finishAbortRef.current?.abort();
    const controller = new AbortController();
    finishAbortRef.current = controller;
    finishMutation.mutate(
      {
        signal: controller.signal,
        onVisible: (fields) => {
          setLivePlan(fields);
        },
      },
      {
        onSuccess: (res) => {
          if (controller.signal.aborted) {
            return;
          }
          setLivePlan(null);
          setPhaseOverride(goalUiPhase(res.goal_status as GoalStatus));
          void goalQuery.refetch();
        },
        onError: (err) => {
          if (controller.signal.aborted) {
            return;
          }
          setLivePlan(null);
          setFinishError(apiErrorMessage(err));
          setPhaseOverride(null);
          void goalQuery.refetch();
        },
      }
    );
  }, [apiErrorMessage, finishMutation, goalQuery]);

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
          className="la-btn-secondary mt-4"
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
        <Link href="/goals" className="la-link">
          ← {t('backToList')}
        </Link>
        <h1 className="mt-6 text-4xl">{tGate('goalsTitle')}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {tGate('goalsBody')}
        </p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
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
        <Link href="/goals" className="la-link">
          ← {t('backToList')}
        </Link>
        <p className="mt-6 text-red-800">
          {apiErrorMessage(goalQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="la-btn-secondary mt-4"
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
    <section className="mx-auto max-w-7xl py-8">
      <Link href="/goals" className="la-link">
        ← {t('backToList')}
      </Link>

      <div className="mt-4 flex flex-wrap items-baseline gap-3">
        <h1 className="la-account-title">{goal.raw_text}</h1>
        <span className="text-sm text-[var(--slate)]">
          {statusLabel(goal.status)}
        </span>
      </div>

      <div className="mt-8">
        {phase !== 'active' ? (
          <div className="border-t border-[var(--bone)] pt-6" role="status">
            <h2>{t('confirmSaveFirst')}</h2>
            <p className="mt-2 text-sm text-[var(--slate)]">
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
            onBeginGenerate={beginFinish}
            generatePending={finishMutation.isPending}
            generateError={finishError}
          />
        ) : null}

        {showPlan ? (
          <PlanPanel
            goalId={goal.id}
            enabled
            onConfirmed={onConfirmed}
            liveSyllabus={livePlan}
          />
        ) : null}

        {phase === 'active' ? (
          <>
            <div className="border-t border-[var(--bone)] pt-6">
              <h2>{t('phaseActive')}</h2>
              <p className="mt-3 text-sm text-[var(--slate)]">
                {t('planConfirmed')}
              </p>
              <p className="mt-2 text-sm text-[var(--slate)]">
                {t('classroomHint')}
              </p>
              {canEnterClassroom(goal.status) ? (
                <Link
                  href={`/goals/${goal.id}/classroom`}
                  className="la-btn mt-4"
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
          </>
        ) : null}

        {phase === 'other' ? (
          <div className="la-card-lg">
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
