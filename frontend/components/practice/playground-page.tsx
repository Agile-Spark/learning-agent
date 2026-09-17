'use client';

import { useCallback, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { Link, usePathname } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useMeQuery,
  usePracticeQuery,
  usePutPracticeCodeMutation,
  useSubmitPracticeRunMutation,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import type { PracticeRun } from '@/lib/schemas/practices';

function RunResultPanel({ run }: { run: PracticeRun }) {
  const t = useTranslations('playground');
  const verdict = run.verdict;
  const passed = verdict?.passed;
  const reasonCodes = verdict?.reason_codes ?? [];

  const statusLabel = (status: string) =>
    t.has(`status.${status}`)
      ? t(`status.${status}` as 'status.queued')
      : status;

  return (
    <section
      className="mt-6 rounded-3xl border border-black/10 bg-[var(--background)] p-6"
      aria-live="polite"
    >
      <h2 className="text-lg font-medium">{t('resultTitle')}</h2>
      <dl className="mt-4 grid gap-3 text-sm">
        <div className="flex flex-wrap gap-2">
          <dt className="text-[var(--muted)]">{t('statusLabel')}：</dt>
          <dd>{statusLabel(run.status)}</dd>
        </div>
        <div>
          <p>
            {passed === true
              ? t('verdictPass')
              : passed === false
                ? t('verdictFail')
                : t('verdictPending')}
          </p>
        </div>
        <div>
          <dt className="text-[var(--muted)]">{t('reasonCodes')}</dt>
          <dd className="mt-1">
            {reasonCodes.length > 0 ? (
              <ul className="list-inside list-disc">
                {reasonCodes.map((code) => (
                  <li key={code}>
                    <code>{code}</code>
                  </li>
                ))}
              </ul>
            ) : (
              <span className="text-[var(--muted)]">{t('noReasonCodes')}</span>
            )}
          </dd>
        </div>
        {run.event_type ? (
          <div className="flex flex-wrap gap-2">
            <dt className="text-[var(--muted)]">{t('eventType')}：</dt>
            <dd>
              <code>{run.event_type}</code>
            </dd>
          </div>
        ) : null}
        {run.snapshot_id ? (
          <div className="flex flex-wrap gap-2">
            <dt className="text-[var(--muted)]">{t('snapshotId')}：</dt>
            <dd>
              <code className="break-all">{run.snapshot_id}</code>
            </dd>
          </div>
        ) : null}
      </dl>
      <p className="mt-4 text-sm text-[var(--muted)]">{t('noMasteryClaim')}</p>
    </section>
  );
}

type Props = {
  practiceId: string;
};

export function PlaygroundPage({ practiceId }: Props) {
  const t = useTranslations('playground');
  const tGate = useTranslations('gate');
  const apiErrorMessage = useApiErrorMessage();
  const pathname = usePathname();
  const [code, setCode] = useState('');
  /** null = follow practice.language from server until the user edits. */
  const [languageDraft, setLanguageDraft] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [lastRun, setLastRun] = useState<PracticeRun | null>(null);

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const practiceQuery = usePracticeQuery(practiceId, authenticated);
  const saveMutation = usePutPracticeCodeMutation(practiceId);
  const runMutation = useSubmitPracticeRunMutation(practiceId);

  const practice = practiceQuery.data;
  // GET practice does not echo source content — editor starts empty each visit.
  const language = languageDraft ?? practice?.language ?? 'python';

  const onSave = () => {
    if (!code.trim()) {
      showToast(t('saveNeedCode'));
      return;
    }
    saveMutation.mutate(
      { content: code, language: language.trim() || null },
      {
        onSuccess: () => {
          setDirty(false);
          showToast(t('saved'));
        },
        onError: (err) => {
          showToast(apiErrorMessage(err));
        },
      }
    );
  };

  const onRun = async () => {
    if (!code.trim() && !practice?.latest_snapshot_id) {
      showToast(t('runNeedCode'));
      return;
    }

    try {
      let snapshotId = practice?.latest_snapshot_id ?? null;
      if (dirty || !snapshotId) {
        if (!code.trim()) {
          showToast(t('runNeedCode'));
          return;
        }
        const snapshot = await saveMutation.mutateAsync({
          content: code,
          language: language.trim() || null,
        });
        snapshotId = snapshot.id;
        setDirty(false);
        showToast(t('saved'));
      }

      const run = await runMutation.mutateAsync({
        body: { snapshot_id: snapshotId },
      });
      setLastRun(run);
    } catch (err) {
      showToast(apiErrorMessage(err));
    }
  };

  const busy = saveMutation.isPending || runMutation.isPending;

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
        <Link href="/practices" className="text-sm text-[var(--accent)]">
          ← {t('backToPractices')}
        </Link>
        <h1 className="mt-8 text-4xl">{tGate('playgroundTitle')}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {tGate('playgroundBody')}
        </p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
        <Link
          href="/practices"
          className="mt-4 inline-block rounded-full border border-black/15 px-5 py-3"
        >
          {tGate('goPractices')}
        </Link>
        {toast ? (
          <p className="mt-6 text-sm text-[var(--muted)]" role="status">
            {toast}
          </p>
        ) : null}
      </section>
    );
  }

  if (practiceQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  if (practiceQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <Link href="/practices" className="text-sm text-[var(--accent)]">
          ← {t('backToPractices')}
        </Link>
        <p className="mt-8 text-red-800">
          {apiErrorMessage(practiceQuery.error) || t('notFound')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void practiceQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  return (
    <section className="py-12">
      <Link href="/practices" className="text-sm text-[var(--accent)]">
        ← {t('backToPractices')}
      </Link>
      <h1 className="mt-8 text-4xl">{practice?.title ?? t('title')}</h1>
      <p className="mt-3 max-w-2xl text-sm text-[var(--muted)]">
        {t('runHint')}
      </p>

      <div className="mt-8 rounded-3xl bg-white p-6 shadow-sm sm:p-8">
        <div className="flex flex-wrap items-end gap-4">
          <div className="min-w-[10rem] flex-1">
            <label
              htmlFor="playground-language"
              className="block text-sm font-medium"
            >
              {t('languageLabel')}
            </label>
            <input
              id="playground-language"
              type="text"
              className="mt-2 w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-2.5 outline-none focus:border-[var(--accent)]"
              value={language}
              onChange={(e) => {
                setLanguageDraft(e.target.value);
                setDirty(true);
              }}
              placeholder={t('languagePlaceholder')}
              disabled={busy}
            />
          </div>
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              className="rounded-full border border-black/15 px-5 py-2.5 disabled:opacity-50"
              onClick={onSave}
              disabled={busy}
            >
              {saveMutation.isPending ? t('saving') : t('save')}
            </button>
            <button
              type="button"
              className="rounded-full bg-[var(--accent)] px-5 py-2.5 text-white disabled:opacity-50"
              onClick={() => {
                void onRun();
              }}
              disabled={busy}
            >
              {runMutation.isPending ? t('running') : t('run')}
            </button>
          </div>
        </div>

        <label
          htmlFor="playground-code"
          className="mt-6 block text-sm font-medium"
        >
          {t('codeLabel')}
        </label>
        <textarea
          id="playground-code"
          className="mt-3 min-h-[280px] w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 font-mono text-sm outline-none focus:border-[var(--accent)]"
          value={code}
          onChange={(e) => {
            setCode(e.target.value);
            setDirty(true);
          }}
          placeholder={t('codePlaceholder')}
          spellCheck={false}
          disabled={busy}
        />

        {lastRun ? <RunResultPanel run={lastRun} /> : null}
      </div>

      {toast ? (
        <p className="mt-6 text-sm text-[var(--muted)]" role="status">
          {toast}
        </p>
      ) : null}
    </section>
  );
}
