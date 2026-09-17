'use client';

import { useCallback, useState } from 'react';
import Link from 'next/link';
import { ClarifyPanel } from '@/components/goals/clarify-panel';
import { DiagnosticPanel } from '@/components/goals/diagnostic-panel';
import { PlanPanel } from '@/components/goals/plan-panel';
import { ProjectPanel } from '@/components/goals/project-panel';
import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import {
  useDevLoginMutation,
  useGoalQuery,
  useMeQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import {
  canEnterClassroom,
  type GoalStatus,
  goalUiPhase,
} from '@/lib/schemas/goals';

function isDevLoginEnabled(): boolean {
  if (process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN === 'true') {
    return true;
  }
  return process.env.NODE_ENV === 'development';
}

function statusLabel(status: GoalStatus): string {
  return copy.goals.status[status] ?? status;
}

type Props = {
  goalId: string;
};

export function GoalDetailPage({ goalId }: Props) {
  const [toast, setToast] = useState<string | null>(null);
  /** Local override to start diagnostic from clarify without waiting for refetch. */
  const [forceDiagnostic, setForceDiagnostic] = useState(false);
  const showDevLogin = isDevLoginEnabled();

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const goalQuery = useGoalQuery(goalId, authenticated);
  const loginMutation = useDevLoginMutation();

  const onDevLogin = () => {
    loginMutation.mutate(
      { display_name: '本地学习者' },
      {
        onError: (err) => {
          showToast(userMessageFromApiError(err));
        },
      }
    );
  };

  const onReadyForDiagnostic = useCallback(() => {
    setForceDiagnostic(true);
    void goalQuery.refetch();
  }, [goalQuery]);

  const onPlanReady = useCallback(() => {
    setForceDiagnostic(false);
    void goalQuery.refetch();
  }, [goalQuery]);

  const onConfirmed = useCallback(() => {
    setForceDiagnostic(false);
    void goalQuery.refetch();
  }, [goalQuery]);

  if (meQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{copy.goals.loading}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {userMessageFromApiError(meQuery.error) || copy.goals.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void meQuery.refetch();
          }}
        >
          {copy.goals.retry}
        </button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="py-12">
        <Link href="/goals" className="text-sm text-[var(--accent)]">
          ← {copy.goals.backToList}
        </Link>
        <h1 className="mt-6 text-4xl">{copy.goals.signedOutTitle}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {copy.goals.signedOutBody}
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          {showDevLogin ? (
            <button
              type="button"
              className="rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
              onClick={onDevLogin}
              disabled={loginMutation.isPending}
            >
              {loginMutation.isPending ? copy.me.loggingIn : copy.me.devLogin}
            </button>
          ) : null}
          <Link
            href="/"
            className="rounded-full border border-black/15 px-5 py-3"
          >
            {copy.goals.goHome}
          </Link>
        </div>
        {toast ? (
          <p className="mt-6 text-sm text-[var(--muted)]" role="status">
            {toast}
          </p>
        ) : null}
      </section>
    );
  }

  if (goalQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{copy.goals.loading}</p>
      </section>
    );
  }

  if (goalQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <Link href="/goals" className="text-sm text-[var(--accent)]">
          ← {copy.goals.backToList}
        </Link>
        <p className="mt-6 text-red-800">
          {userMessageFromApiError(goalQuery.error) || copy.goals.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void goalQuery.refetch();
          }}
        >
          {copy.goals.retry}
        </button>
      </section>
    );
  }

  const goal = goalQuery.data;
  if (!goal) {
    return null;
  }

  const phase = goalUiPhase(goal.status);
  const showDiagnostic =
    phase === 'diagnostic' || (forceDiagnostic && phase === 'clarify');
  const showPlan = phase === 'plan';
  const showActive = phase === 'active';
  const showClarify = phase === 'clarify' && !forceDiagnostic;

  // Diagnostic GET only while diagnosing, or when entering from clarify.
  // Never after plan_ready+ (would 422).
  const status = goal.status;
  const safeDiagnosticEnabled =
    status === 'diagnosing' ||
    (forceDiagnostic && (status === 'draft' || status === 'clarifying'));

  const planEnabled =
    status === 'plan_ready' || status === 'awaiting_confirmation';

  return (
    <section className="py-12">
      <Link href="/goals" className="text-sm text-[var(--accent)]">
        ← {copy.goals.backToList}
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
        {showClarify ? (
          <ClarifyPanel
            goal={goal}
            onReadyForDiagnostic={onReadyForDiagnostic}
          />
        ) : null}

        {showDiagnostic && safeDiagnosticEnabled ? (
          <DiagnosticPanel
            goalId={goal.id}
            enabled={safeDiagnosticEnabled}
            onPlanReady={onPlanReady}
          />
        ) : null}

        {showPlan ? (
          <PlanPanel
            goalId={goal.id}
            enabled={planEnabled}
            onConfirmed={onConfirmed}
          />
        ) : null}

        {showActive ? (
          <div className="grid gap-0">
            <div className="rounded-3xl bg-white p-6 shadow-sm">
              <h2 className="text-2xl">{copy.goals.phaseActive}</h2>
              <p className="mt-3 text-[var(--muted)]">
                {copy.goals.planConfirmed}
              </p>
              <p className="mt-2 text-sm text-[var(--muted)]">
                {copy.goals.classroomHint}
              </p>
              {canEnterClassroom(goal.status) ? (
                <Link
                  href={`/goals/${goal.id}/classroom`}
                  className="mt-6 inline-block rounded-full bg-[var(--accent)] px-5 py-3 text-white"
                >
                  {copy.goals.enterClassroom}
                </Link>
              ) : null}
            </div>
            <ProjectPanel
              goalId={goal.id}
              enabled={canEnterClassroom(goal.status)}
            />
          </div>
        ) : null}

        {phase === 'other' ? (
          <div className="rounded-3xl bg-white p-6 shadow-sm">
            <p className="text-[var(--muted)]">{copy.goals.otherStatus}</p>
          </div>
        ) : null}
      </div>

      {toast ? (
        <p className="mt-6 text-sm text-[var(--muted)]" role="status">
          {toast}
        </p>
      ) : null}
    </section>
  );
}
