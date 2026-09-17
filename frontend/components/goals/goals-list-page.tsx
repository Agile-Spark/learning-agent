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
        <AuthGateActions returnPath={pathname} showHomeLink className="mt-8" />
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
    <section className="py-12">
      <h1 className="text-4xl">{t('title')}</h1>
      <p className="mt-3 text-[var(--muted)]">{t('subtitle')}</p>

      <form
        className="mt-10 rounded-3xl bg-white p-6 shadow-sm"
        onSubmit={(e) => {
          e.preventDefault();
          onCreate();
        }}
      >
        <label htmlFor="goal-raw-text" className="block text-sm font-medium">
          {t('createLabel')}
        </label>
        <textarea
          id="goal-raw-text"
          className="mt-3 w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)]"
          rows={3}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={t('createPlaceholder')}
          maxLength={4000}
          disabled={createMutation.isPending}
        />
        <button
          type="submit"
          className="mt-4 rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
          disabled={createMutation.isPending}
        >
          {createMutation.isPending ? t('creating') : t('createSubmit')}
        </button>
      </form>

      {items.length === 0 ? (
        <div className="mt-10 rounded-3xl border border-dashed p-12 text-center">
          <p className="text-[var(--muted)]">{t('empty')}</p>
          <p className="mt-2 text-sm text-[var(--muted)]">{t('emptyHint')}</p>
        </div>
      ) : (
        <ul className="mt-10 grid gap-4" aria-label={t('title')}>
          {items.map((goal) => (
            <li key={goal.id}>
              <Link
                href={`/goals/${goal.id}`}
                className="block rounded-3xl bg-white p-6 shadow-sm transition hover:ring-1 hover:ring-[var(--accent)]/30"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="line-clamp-2 text-lg leading-snug">
                    {goal.raw_text}
                  </p>
                  <span className="shrink-0 rounded-full bg-[var(--background)] px-3 py-1 text-sm text-[var(--muted)]">
                    {statusLabel(goal.status)}
                  </span>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {toast ? (
        <p className="mt-6 text-sm text-[var(--muted)]" role="status">
          {toast}
        </p>
      ) : null}
    </section>
  );
}
