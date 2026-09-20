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

function PracticeRow({ practice }: { practice: Practice }) {
  const t = useTranslations('practices');
  const locale = useLocale();
  const hasSnapshot = Boolean(practice.latest_snapshot_id);
  return (
    <li className="border-b border-[var(--bone)]">
      <div className="flex items-center justify-between gap-4 py-2 text-sm">
        <div className="min-w-0">
          <Link
            href={`/practices/${practice.id}/playground`}
            className="block truncate"
          >
            {practice.title}
          </Link>
          <p className="truncate text-xs text-[var(--slate)]">
            {formatWhen(practice.created_at ?? practice.updated_at, locale)}
            {' · '}
            {practice.language ?? t('languageDefault')}
            {' · '}
            {hasSnapshot ? t('hasSnapshot') : t('noSnapshot')}
          </p>
        </div>
        <Link
          href={`/practices/${practice.id}/playground`}
          className="la-link shrink-0"
        >
          {t('openPlayground')}
        </Link>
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
        <AuthGateActions returnPath={pathname} className="mt-8" />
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
    <section className="mx-auto max-w-7xl py-8">
      <h1 className="la-account-title">{t('title')}</h1>
      <p className="mt-2 text-sm text-[var(--slate)]">{t('subtitle')}</p>

      <form
        className="mt-6 flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          onCreate();
        }}
      >
        <label htmlFor="practice-title" className="sr-only">
          {t('createLabel')}
        </label>
        <input
          id="practice-title"
          type="text"
          className="min-w-0 flex-1 rounded-full border border-[var(--cloud)] bg-white px-4 py-2 outline-none focus:border-[var(--ink)]"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={t('createPlaceholder')}
          maxLength={200}
          disabled={createMutation.isPending}
        />
        <button
          type="submit"
          className="la-btn"
          disabled={createMutation.isPending}
        >
          {createMutation.isPending ? t('creating') : t('createSubmit')}
        </button>
      </form>

      {items.length === 0 ? (
        <p className="mt-6 text-sm text-[var(--slate)]">{t('empty')}</p>
      ) : (
        <ul className="mt-4" aria-label={t('title')}>
          {items.map((practice) => (
            <PracticeRow key={practice.id} practice={practice} />
          ))}
        </ul>
      )}

      {toast ? (
        <p className="mt-4 text-sm text-[var(--muted)]" role="status">
          {toast}
        </p>
      ) : null}
    </section>
  );
}
