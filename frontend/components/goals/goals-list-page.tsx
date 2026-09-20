'use client';

import { useCallback, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { Link, usePathname, useRouter } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useCreateGoalMutation,
  useGoalsListQuery,
  useMeQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import type { GoalStatus } from '@/lib/schemas/goals';

export function GoalsListPage() {
  const t = useTranslations('goals');
  const tGate = useTranslations('gate');
  const apiErrorMessage = useApiErrorMessage();
  const router = useRouter();
  const pathname = usePathname();
  const [draft, setDraft] = useState('');
  const [toast, setToast] = useState<string | null>(null);

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const statusLabel = useCallback(
    (status: GoalStatus) =>
      t.has(`status.${status}`)
        ? t(`status.${status}` as 'status.draft')
        : status,
    [t]
  );

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const goalsQuery = useGoalsListQuery(authenticated);
  const createMutation = useCreateGoalMutation();

  const onCreate = () => {
    const text = draft.trim();
    if (!text) {
      showToast(t('createNeedText'));
      return;
    }
    createMutation.mutate(
      { raw_text: text },
      {
        onSuccess: (goal) => {
          setDraft('');
          router.push(`/goals/${goal.id}`);
        },
        onError: (err) => {
          showToast(apiErrorMessage(err));
        },
      }
    );
  };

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
        <h1 className="text-4xl">{tGate('goalsTitle')}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {tGate('goalsBody')}
        </p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
        {toast ? (
          <p className="mt-6 text-sm text-[var(--muted)]" role="status">
            {toast}
          </p>
        ) : null}
      </section>
    );
  }

  if (goalsQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  if (goalsQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(goalsQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void goalsQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  const items = goalsQuery.data?.items ?? [];

  return (
    <section className="mx-auto max-w-7xl py-8">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onCreate();
        }}
      >
        <p className="text-sm text-[var(--slate)]">{t('chatLead')}</p>
        <label htmlFor="goal-raw-text" className="sr-only">
          {t('createLabel')}
        </label>
        <div className="la-composer">
          <textarea
            id="goal-raw-text"
            className="max-h-40 min-h-32 flex-1 resize-none px-2 py-2"
            rows={2}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={t('createPlaceholder')}
            maxLength={4000}
            disabled={createMutation.isPending}
          />
          <button
            type="submit"
            className="la-btn"
            disabled={createMutation.isPending}
          >
            {createMutation.isPending ? t('creating') : t('chatSend')}
          </button>
        </div>
      </form>

      {toast ? (
        <p className="mt-3 text-sm text-[var(--muted)]" role="status">
          {toast}
        </p>
      ) : null}

      {items.length === 0 ? (
        <p className="mt-8 text-sm text-[var(--slate)]">{t('empty')}</p>
      ) : (
        <ul className="mt-8" aria-label={t('historyLabel')}>
          {items.map((goal) => (
            <li key={goal.id} className="border-b border-[var(--bone)]">
              <Link
                href={`/goals/${goal.id}`}
                className="flex items-center justify-between gap-4 py-3 text-sm"
              >
                <span className="truncate">{goal.raw_text}</span>
                <span className="shrink-0 text-xs text-[var(--slate)]">
                  {statusLabel(goal.status)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
