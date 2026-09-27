'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth-gate-actions';
import { LearningProgressCard } from '@/components/learning-progress-card';
import { LinkButton } from '@/components/link-button';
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
import { DiagnosticPanel } from '@/views/diagnostic-panel';
import { PlanPanel } from '@/views/plan-panel';
import { ProjectPanel } from '@/views/project-panel';
import { Button } from '@heroui/react';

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
        <p className="text-muted">{t('loading')}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(meQuery.error) || t('loadError')}
        </p>
        <Button
          className="mt-4"
          variant="secondary"
          onPress={() => {
            void meQuery.refetch();
          }}
        >
          {t('retry')}
        </Button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="py-12">
        <Link href="/goals" className="text-sm font-medium text-accent">
          ← {t('backToList')}
        </Link>
        <h1 className="mt-6 text-4xl">{tGate('goalsTitle')}</h1>
        <p className="mt-4 max-w-lg text-muted">{tGate('goalsBody')}</p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
      </section>
    );
  }

  if (goalQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-muted">{t('loading')}</p>
      </section>
    );
  }

  if (goalQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <Link href="/goals" className="text-sm font-medium text-accent">
          ← {t('backToList')}
        </Link>
        <p className="mt-6 text-red-800">
          {apiErrorMessage(goalQuery.error) || t('loadError')}
        </p>
        <Button
          className="mt-4"
          variant="secondary"
          onPress={() => {
            void goalQuery.refetch();
          }}
        >
          {t('retry')}
        </Button>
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
      <Link href="/goals" className="text-sm font-medium text-accent">
        ← {t('backToList')}
      </Link>

      <div className="mt-4 flex flex-wrap items-baseline gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">
          {goal.raw_text}
        </h1>
        <span className="text-sm text-muted">{statusLabel(goal.status)}</span>
      </div>

      <div className="mt-8">
        {phase !== 'active' ? (
          <div className="border-t border-border pt-6" role="status">
            <h2>{t('confirmSaveFirst')}</h2>
            <p className="mt-2 text-sm text-muted">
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
            <div className="border-t border-border pt-6">
              <h2>{t('phaseActive')}</h2>
              <p className="mt-3 text-sm text-muted">{t('planConfirmed')}</p>
              <p className="mt-2 text-sm text-muted">{t('classroomHint')}</p>
              {canEnterClassroom(goal.status) ? (
                <LinkButton
                  className="mt-4"
                  href={`/goals/${goal.id}/classroom`}
                >
                  {t('enterClassroom')}
                </LinkButton>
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
          <div className="rounded-3xl border border-border bg-surface p-6">
            <p className="text-muted">{t('noSeparateClarify')}</p>
            <p className="mt-2 text-sm text-muted">{t('otherStatus')}</p>
          </div>
        ) : null}
      </div>
    </section>
  );
}
