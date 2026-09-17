'use client';

import { useCallback, useState } from 'react';
import { useLocale, useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { Link, usePathname, useRouter } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useCreatePracticeMutation,
  useMeQuery,
  usePracticesListQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import type { Practice } from '@/lib/schemas/practices';

function formatWhen(iso: string | null | undefined, locale: string): string {
  if (!iso) {
    return '—';
  }
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) {
    return iso;
  }
  return d.toLocaleString(locale === 'en' ? 'en-US' : 'zh-CN');
}

function PracticeCard({ practice }: { practice: Practice }) {
  const t = useTranslations('practices');
  const locale = useLocale();
  const hasSnapshot = Boolean(practice.latest_snapshot_id);
  return (
    <li>
      <div className="rounded-3xl bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="text-lg leading-snug">{practice.title}</h2>
            <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm text-[var(--muted)]">
              <div>
                <dt className="inline">{t('createdAt')}：</dt>
                <dd className="inline">
                  {formatWhen(
                    practice.created_at ?? practice.updated_at,
                    locale
                  )}
                </dd>
              </div>
              <div>
                <dt className="inline">{t('language')}：</dt>
                <dd className="inline">
                  {practice.language ?? t('languageDefault')}
                </dd>
              </div>
              <div>
                <dd className="inline">
                  {hasSnapshot ? t('hasSnapshot') : t('noSnapshot')}
                </dd>
              </div>
            </dl>
          </div>
          <Link
            href={`/practices/${practice.id}/playground`}
            className="shrink-0 rounded-full bg-[var(--accent)] px-5 py-2.5 text-sm text-white"
          >
            {t('openPlayground')}
          </Link>
        </div>
      </div>
    </li>
  );
}

export function PracticesListPage() {
  const t = useTranslations('practices');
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

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const practicesQuery = usePracticesListQuery(authenticated);
  const createMutation = useCreatePracticeMutation();

  const onCreate = () => {
    const title = draft.trim();
    if (!title) {
      showToast(t('createNeedTitle'));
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
        <h1 className="text-4xl">{tGate('practicesTitle')}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {tGate('practicesBody')}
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

  if (practicesQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  if (practicesQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(practicesQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void practicesQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  const items = practicesQuery.data?.items ?? [];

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
        <label htmlFor="practice-title" className="block text-sm font-medium">
          {t('createLabel')}
        </label>
        <input
          id="practice-title"
          type="text"
          className="mt-3 w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)]"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={t('createPlaceholder')}
          maxLength={200}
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
