'use client';

import { useCallback, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import {
  useCreateGoalMutation,
  useDevLoginMutation,
  useGoalsListQuery,
  useMeQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import type { GoalStatus } from '@/lib/schemas/goals';

function isDevLoginEnabled(): boolean {
  if (process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN === 'true') {
    return true;
  }
  return process.env.NODE_ENV === 'development';
}

function statusLabel(status: GoalStatus): string {
  return copy.goals.status[status] ?? status;
}

export function GoalsListPage() {
  const router = useRouter();
  const [draft, setDraft] = useState('');
  const [toast, setToast] = useState<string | null>(null);
  const showDevLogin = isDevLoginEnabled();

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const goalsQuery = useGoalsListQuery(authenticated);
  const createMutation = useCreateGoalMutation();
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

  const onCreate = () => {
    const text = draft.trim();
    if (!text) {
      showToast(copy.goals.createNeedText);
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
          showToast(userMessageFromApiError(err));
        },
      }
    );
  };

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
        <h1 className="text-4xl">{copy.goals.signedOutTitle}</h1>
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

  if (goalsQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{copy.goals.loading}</p>
      </section>
    );
  }

  if (goalsQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {userMessageFromApiError(goalsQuery.error) || copy.goals.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void goalsQuery.refetch();
          }}
        >
          {copy.goals.retry}
        </button>
      </section>
    );
  }

  const items = goalsQuery.data?.items ?? [];

  return (
    <section className="py-12">
      <h1 className="text-4xl">{copy.goals.title}</h1>
      <p className="mt-3 text-[var(--muted)]">{copy.goals.subtitle}</p>

      <form
        className="mt-10 rounded-3xl bg-white p-6 shadow-sm"
        onSubmit={(e) => {
          e.preventDefault();
          onCreate();
        }}
      >
        <label htmlFor="goal-raw-text" className="block text-sm font-medium">
          {copy.goals.createLabel}
        </label>
        <textarea
          id="goal-raw-text"
          className="mt-3 w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)]"
          rows={3}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={copy.goals.createPlaceholder}
          maxLength={4000}
          disabled={createMutation.isPending}
        />
        <button
          type="submit"
          className="mt-4 rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
          disabled={createMutation.isPending}
        >
          {createMutation.isPending
            ? copy.goals.creating
            : copy.goals.createSubmit}
        </button>
      </form>

      {items.length === 0 ? (
        <div className="mt-10 rounded-3xl border border-dashed p-12 text-center">
          <p className="text-[var(--muted)]">{copy.goals.empty}</p>
          <p className="mt-2 text-sm text-[var(--muted)]">
            {copy.goals.emptyHint}
          </p>
        </div>
      ) : (
        <ul className="mt-10 grid gap-4" aria-label={copy.goals.title}>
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
