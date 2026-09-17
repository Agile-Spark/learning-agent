'use client';

import { useCallback, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import {
  useCreatePracticeMutation,
  useDevLoginMutation,
  useMeQuery,
  usePracticesListQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import type { Practice } from '@/lib/schemas/practices';

function isDevLoginEnabled(): boolean {
  if (process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN === 'true') {
    return true;
  }
  return process.env.NODE_ENV === 'development';
}

function formatWhen(iso: string | null | undefined): string {
  if (!iso) {
    return '—';
  }
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) {
    return iso;
  }
  return d.toLocaleString();
}

function PracticeCard({ practice }: { practice: Practice }) {
  const hasSnapshot = Boolean(practice.latest_snapshot_id);
  return (
    <li>
      <div className="rounded-3xl bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="text-lg leading-snug">{practice.title}</h2>
            <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm text-[var(--muted)]">
              <div>
                <dt className="inline">{copy.practices.createdAt}：</dt>
                <dd className="inline">
                  {formatWhen(practice.created_at ?? practice.updated_at)}
                </dd>
              </div>
              <div>
                <dt className="inline">{copy.practices.language}：</dt>
                <dd className="inline">
                  {practice.language ?? copy.practices.languageDefault}
                </dd>
              </div>
              <div>
                <dd className="inline">
                  {hasSnapshot
                    ? copy.practices.hasSnapshot
                    : copy.practices.noSnapshot}
                </dd>
              </div>
            </dl>
          </div>
          <Link
            href={`/practices/${practice.id}/playground`}
            className="shrink-0 rounded-full bg-[var(--accent)] px-5 py-2.5 text-sm text-white"
          >
            {copy.practices.openPlayground}
          </Link>
        </div>
      </div>
    </li>
  );
}

export function PracticesListPage() {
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
  const practicesQuery = usePracticesListQuery(authenticated);
  const createMutation = useCreatePracticeMutation();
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
    const title = draft.trim();
    if (!title) {
      showToast(copy.practices.createNeedTitle);
      return;
    }
    createMutation.mutate(
      { title, language: 'python' },
      {
        onSuccess: (practice) => {
          setDraft('');
          router.push(`/practices/${practice.id}/playground`);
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
        <p className="text-[var(--muted)]">{copy.practices.loading}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {userMessageFromApiError(meQuery.error) || copy.practices.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void meQuery.refetch();
          }}
        >
          {copy.practices.retry}
        </button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="py-12">
        <h1 className="text-4xl">{copy.practices.signedOutTitle}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {copy.practices.signedOutBody}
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
            {copy.practices.goHome}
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

  if (practicesQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{copy.practices.loading}</p>
      </section>
    );
  }

  if (practicesQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {userMessageFromApiError(practicesQuery.error) ||
            copy.practices.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void practicesQuery.refetch();
          }}
        >
          {copy.practices.retry}
        </button>
      </section>
    );
  }

  const items = practicesQuery.data?.items ?? [];

  return (
    <section className="py-12">
      <h1 className="text-4xl">{copy.practices.title}</h1>
      <p className="mt-3 text-[var(--muted)]">{copy.practices.subtitle}</p>

      <form
        className="mt-10 rounded-3xl bg-white p-6 shadow-sm"
        onSubmit={(e) => {
          e.preventDefault();
          onCreate();
        }}
      >
        <label htmlFor="practice-title" className="block text-sm font-medium">
          {copy.practices.createLabel}
        </label>
        <input
          id="practice-title"
          type="text"
          className="mt-3 w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)]"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={copy.practices.createPlaceholder}
          maxLength={200}
          disabled={createMutation.isPending}
        />
        <button
          type="submit"
          className="mt-4 rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
          disabled={createMutation.isPending}
        >
          {createMutation.isPending
            ? copy.practices.creating
            : copy.practices.createSubmit}
        </button>
      </form>

      {items.length === 0 ? (
        <div className="mt-10 rounded-3xl border border-dashed p-12 text-center">
          <p className="text-[var(--muted)]">{copy.practices.empty}</p>
          <p className="mt-2 text-sm text-[var(--muted)]">
            {copy.practices.emptyHint}
          </p>
        </div>
      ) : (
        <ul className="mt-10 grid gap-4" aria-label={copy.practices.title}>
          {items.map((practice) => (
            <PracticeCard key={practice.id} practice={practice} />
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
