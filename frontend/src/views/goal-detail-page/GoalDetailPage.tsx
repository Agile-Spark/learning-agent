'use client';

import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth-gate-actions';
import { Link, usePathname } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useGoalDetailQuery,
  useGoalQuery,
  useMeQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import { GoalLearningFacts } from '@/views/goal-detail-page/GoalLearningFacts';
import { Button } from '@heroui/react';

export function GoalDetailPage({ goalId }: { goalId: string }) {
  const t = useTranslations('goals');
  const tGate = useTranslations('gate');
  const pathname = usePathname();
  const apiErrorMessage = useApiErrorMessage();
  const me = useMeQuery();
  const goal = useGoalQuery(goalId, me.isSuccess);
  const detail = useGoalDetailQuery(goalId, me.isSuccess);
  if (me.isPending || (me.isSuccess && (goal.isPending || detail.isPending)))
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-muted">{t('loading')}</p>
      </section>
    );
  if (me.isError && isUnauthenticated(me.error))
    return (
      <section className="py-12">
        <Link href="/goals" className="text-sm font-medium text-accent">
          ← {t('backToList')}
        </Link>
        <h1 className="mt-6 text-4xl">{tGate('goalsTitle')}</h1>
        <p className="mt-4 text-muted">{tGate('goalsBody')}</p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
      </section>
    );
  const loadError = me.error ?? goal.error ?? detail.error;
  if (loadError)
    return (
      <section className="py-16" role="alert">
        <Link href="/goals" className="text-sm font-medium text-accent">
          ← {t('backToList')}
        </Link>
        <p className="mt-6 text-danger">{apiErrorMessage(loadError)}</p>
        <Button
          className="mt-4"
          variant="secondary"
          onPress={() => {
            void me.refetch();
            void goal.refetch();
            void detail.refetch();
          }}
        >
          {t('retry')}
        </Button>
      </section>
    );
  if (!goal.data || !detail.data) return null;
  const phase = detail.data.goal.goal_phase ?? goal.data.goal_phase;
  return (
    <section className="mx-auto max-w-5xl py-8">
      <Link href="/goals" className="text-sm font-medium text-accent">
        ← {t('backToList')}
      </Link>
      <div className="mt-5 flex flex-wrap items-baseline gap-3">
        <h1 className="min-w-0 text-2xl font-semibold break-words">
          {goal.data.raw_text}
        </h1>
        <span className="text-sm text-muted">
          {phase ? t(`phase.${phase}`) : goal.data.status}
        </span>
      </div>
      <GoalLearningFacts key={goalId} goalId={goalId} detail={detail.data} />
    </section>
  );
}
