'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import { useClarifyGoalMutation } from '@/lib/query/hooks';
import type { Goal } from '@/lib/schemas/goals';

type Props = {
  goal: Goal;
  onReadyForDiagnostic: () => void;
};

function readParsedString(
  fields: Record<string, unknown>,
  key: string
): string | null {
  const value = fields[key];
  return typeof value === 'string' && value.trim() ? value : null;
}

function readStringArray(
  fields: Record<string, unknown>,
  key: string
): string[] {
  const value = fields[key];
  if (!Array.isArray(value)) {
    return [];
  }
  return value.filter((v): v is string => typeof v === 'string');
}

function readConfirmed(
  fields: Record<string, unknown>
): Record<string, string> {
  const raw = fields.confirmed;
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return {};
  }
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(raw as Record<string, unknown>)) {
    if (typeof v === 'string' && v.trim()) {
      out[k] = v;
    }
  }
  return out;
}

export function ClarifyPanel({ goal, onReadyForDiagnostic }: Props) {
  const t = useTranslations('goals');
  const apiErrorMessage = useApiErrorMessage();
  const [answer, setAnswer] = useState('');
  const [error, setError] = useState<string | null>(null);
  const clarify = useClarifyGoalMutation(goal.id);

  const fieldLabel = (key: string) =>
    t.has(`fieldLabels.${key}`)
      ? t(`fieldLabels.${key}` as 'fieldLabels.tech_topic')
      : key;

  const liveGoal = clarify.data?.goal ?? goal;
  const fields = liveGoal.parsed_fields ?? {};
  const nextQuestion =
    clarify.data?.next_question ?? readParsedString(fields, 'next_question');
  const nextField =
    clarify.data?.next_field ?? readParsedString(fields, 'next_field');
  const confirmed = readConfirmed(fields);
  const confirmedKeys =
    clarify.data?.confirmed_fields ?? Object.keys(confirmed);
  const ambiguities =
    clarify.data?.ambiguities ?? readStringArray(fields, 'ambiguities');
  const clarifyComplete =
    !nextQuestion && (ambiguities.length === 0 || confirmedKeys.length >= 4);

  const onSubmit = (e: React.SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    const text = answer.trim();
    if (!text) {
      return;
    }
    const body =
      nextField != null
        ? { answers: { [nextField]: text }, message: text }
        : { message: text };
    clarify.mutate(body, {
      onSuccess: (res) => {
        setAnswer('');
        if (!res.next_question && (res.ambiguities?.length ?? 0) === 0) {
          onReadyForDiagnostic();
        }
      },
      onError: (err) => {
        setError(apiErrorMessage(err));
      },
    });
  };

  if (clarifyComplete) {
    return (
      <div className="rounded-3xl bg-white p-6 shadow-sm">
        <h2 className="text-2xl">{t('phaseClarify')}</h2>
        <p className="mt-3 text-[var(--muted)]">{t('clarifyDone')}</p>
        {confirmedKeys.length > 0 ? (
          <ul className="mt-4 space-y-1 text-sm">
            {confirmedKeys.map((key) => (
              <li key={key}>
                <span className="text-[var(--muted)]">{fieldLabel(key)}：</span>
                {confirmed[key] ?? '—'}
              </li>
            ))}
          </ul>
        ) : null}
        <button
          type="button"
          className="mt-6 rounded-full bg-[var(--accent)] px-5 py-3 text-white"
          onClick={onReadyForDiagnostic}
        >
          {t('startDiagnostic')}
        </button>
      </div>
    );
  }

  return (
    <div className="rounded-3xl bg-white p-6 shadow-sm">
      <h2 className="text-2xl">{t('phaseClarify')}</h2>
      <p className="mt-2 text-sm text-[var(--muted)]">{t('clarifyIntro')}</p>

      {confirmedKeys.length > 0 ? (
        <div className="mt-4">
          <p className="text-sm font-medium">{t('confirmedFields')}</p>
          <ul className="mt-2 space-y-1 text-sm text-[var(--muted)]">
            {confirmedKeys.map((key) => (
              <li key={key}>
                {fieldLabel(key)}
                {confirmed[key] ? `：${confirmed[key]}` : ''}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <form className="mt-6" onSubmit={onSubmit}>
        <p className="text-lg leading-relaxed" role="status">
          {nextQuestion ?? t('clarifyPlaceholder')}
        </p>
        {nextField ? (
          <p className="mt-2 text-sm text-[var(--muted)]">
            {fieldLabel(nextField)}
          </p>
        ) : null}
        <label htmlFor="clarify-answer" className="sr-only">
          {t('clarifyPlaceholder')}
        </label>
        <textarea
          id="clarify-answer"
          className="mt-4 w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)]"
          rows={3}
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          placeholder={t('clarifyPlaceholder')}
          maxLength={4000}
          disabled={clarify.isPending}
        />
        <button
          type="submit"
          className="mt-4 rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
          disabled={clarify.isPending || !answer.trim()}
        >
          {clarify.isPending ? t('clarifying') : t('clarifySubmit')}
        </button>
      </form>

      {error ? (
        <p className="mt-4 text-sm text-red-800" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
