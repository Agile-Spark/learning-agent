'use client';

import { useCallback, useState } from 'react';
import Link from 'next/link';
import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import {
  useDevLoginMutation,
  useMeQuery,
  usePracticeQuery,
  usePutPracticeCodeMutation,
  useSubmitPracticeRunMutation,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import type { PracticeRun } from '@/lib/schemas/practices';

function isDevLoginEnabled(): boolean {
  if (process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN === 'true') {
    return true;
  }
  return process.env.NODE_ENV === 'development';
}

function statusLabel(status: string): string {
  return copy.playground.status[status] ?? status;
}

function RunResultPanel({ run }: { run: PracticeRun }) {
  const verdict = run.verdict;
  const passed = verdict?.passed;
  const reasonCodes = verdict?.reason_codes ?? [];

  return (
    <section
      className="mt-6 rounded-3xl border border-black/10 bg-[var(--background)] p-6"
      aria-live="polite"
    >
      <h2 className="text-lg font-medium">{copy.playground.resultTitle}</h2>
      <dl className="mt-4 grid gap-3 text-sm">
        <div className="flex flex-wrap gap-2">
          <dt className="text-[var(--muted)]">
            {copy.playground.statusLabel}：
          </dt>
          <dd>{statusLabel(run.status)}</dd>
        </div>
        <div>
          <p>
            {passed === true
              ? copy.playground.verdictPass
              : passed === false
                ? copy.playground.verdictFail
                : copy.playground.verdictPending}
          </p>
        </div>
        <div>
          <dt className="text-[var(--muted)]">{copy.playground.reasonCodes}</dt>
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
              <span className="text-[var(--muted)]">
                {copy.playground.noReasonCodes}
              </span>
            )}
          </dd>
        </div>
        {run.event_type ? (
          <div className="flex flex-wrap gap-2">
            <dt className="text-[var(--muted)]">
              {copy.playground.eventType}：
            </dt>
            <dd>
              <code>{run.event_type}</code>
            </dd>
          </div>
        ) : null}
        {run.snapshot_id ? (
          <div className="flex flex-wrap gap-2">
            <dt className="text-[var(--muted)]">
              {copy.playground.snapshotId}：
            </dt>
            <dd>
              <code className="break-all">{run.snapshot_id}</code>
            </dd>
          </div>
        ) : null}
      </dl>
      <p className="mt-4 text-sm text-[var(--muted)]">
        {copy.playground.noMasteryClaim}
      </p>
    </section>
  );
}

type Props = {
  practiceId: string;
};

export function PlaygroundPage({ practiceId }: Props) {
  const [code, setCode] = useState('');
  /** null = follow practice.language from server until the user edits. */
  const [languageDraft, setLanguageDraft] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [lastRun, setLastRun] = useState<PracticeRun | null>(null);
  const showDevLogin = isDevLoginEnabled();

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const practiceQuery = usePracticeQuery(practiceId, authenticated);
  const saveMutation = usePutPracticeCodeMutation(practiceId);
  const runMutation = useSubmitPracticeRunMutation(practiceId);
  const loginMutation = useDevLoginMutation();

  const practice = practiceQuery.data;
  // GET practice does not echo source content — editor starts empty each visit.
  const language = languageDraft ?? practice?.language ?? 'python';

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

  const onSave = () => {
    if (!code.trim()) {
      showToast(copy.playground.saveNeedCode);
      return;
    }
    saveMutation.mutate(
      { content: code, language: language.trim() || null },
      {
        onSuccess: () => {
          setDirty(false);
          showToast(copy.playground.saved);
        },
        onError: (err) => {
          showToast(userMessageFromApiError(err));
        },
      }
    );
  };

  const onRun = async () => {
    if (!code.trim() && !practice?.latest_snapshot_id) {
      showToast(copy.playground.runNeedCode);
      return;
    }

    try {
      let snapshotId = practice?.latest_snapshot_id ?? null;
      if (dirty || !snapshotId) {
        if (!code.trim()) {
          showToast(copy.playground.runNeedCode);
          return;
        }
        const snapshot = await saveMutation.mutateAsync({
          content: code,
          language: language.trim() || null,
        });
        snapshotId = snapshot.id;
        setDirty(false);
        showToast(copy.playground.saved);
      }

      const run = await runMutation.mutateAsync({
        body: { snapshot_id: snapshotId },
      });
      setLastRun(run);
    } catch (err) {
      showToast(userMessageFromApiError(err));
    }
  };

  const busy = saveMutation.isPending || runMutation.isPending;

  if (meQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{copy.playground.loading}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {userMessageFromApiError(meQuery.error) || copy.playground.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void meQuery.refetch();
          }}
        >
          {copy.playground.retry}
        </button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="py-12">
        <Link href="/practices" className="text-sm text-[var(--accent)]">
          ← {copy.playground.backToPractices}
        </Link>
        <h1 className="mt-8 text-4xl">{copy.playground.signedOutTitle}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {copy.playground.signedOutBody}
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
            href="/practices"
            className="rounded-full border border-black/15 px-5 py-3"
          >
            {copy.playground.goPractices}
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

  if (practiceQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{copy.playground.loading}</p>
      </section>
    );
  }

  if (practiceQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <Link href="/practices" className="text-sm text-[var(--accent)]">
          ← {copy.playground.backToPractices}
        </Link>
        <p className="mt-8 text-red-800">
          {userMessageFromApiError(practiceQuery.error) ||
            copy.playground.notFound}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void practiceQuery.refetch();
          }}
        >
          {copy.playground.retry}
        </button>
      </section>
    );
  }

  return (
    <section className="py-12">
      <Link href="/practices" className="text-sm text-[var(--accent)]">
        ← {copy.playground.backToPractices}
      </Link>
      <h1 className="mt-8 text-4xl">
        {practice?.title ?? copy.playground.title}
      </h1>
      <p className="mt-3 max-w-2xl text-sm text-[var(--muted)]">
        {copy.playground.runHint}
      </p>

      <div className="mt-8 rounded-3xl bg-white p-6 shadow-sm sm:p-8">
        <div className="flex flex-wrap items-end gap-4">
          <div className="min-w-[10rem] flex-1">
            <label
              htmlFor="playground-language"
              className="block text-sm font-medium"
            >
              {copy.playground.languageLabel}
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
              placeholder={copy.playground.languagePlaceholder}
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
              {saveMutation.isPending
                ? copy.playground.saving
                : copy.playground.save}
            </button>
            <button
              type="button"
              className="rounded-full bg-[var(--accent)] px-5 py-2.5 text-white disabled:opacity-50"
              onClick={() => {
                void onRun();
              }}
              disabled={busy}
            >
              {runMutation.isPending
                ? copy.playground.running
                : copy.playground.run}
            </button>
          </div>
        </div>

        <label
          htmlFor="playground-code"
          className="mt-6 block text-sm font-medium"
        >
          {copy.playground.codeLabel}
        </label>
        <textarea
          id="playground-code"
          className="mt-3 min-h-[280px] w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 font-mono text-sm outline-none focus:border-[var(--accent)]"
          value={code}
          onChange={(e) => {
            setCode(e.target.value);
            setDirty(true);
          }}
          placeholder={copy.playground.codePlaceholder}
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
