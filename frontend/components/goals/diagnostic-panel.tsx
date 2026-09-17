'use client';

import { useEffect, useState } from 'react';
import { useTranslations } from 'next-intl';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useDiagnosticQuery,
  useSubmitDiagnosticAnswerMutation,
} from '@/lib/query/hooks';
import type {
  DiagnosticItemPublic,
  DiagnosticSessionResponse,
} from '@/lib/schemas/goals';

type Props = {
  goalId: string;
  /** When true, fetch GET /diagnostic (only while diagnosing / entering). */
  enabled: boolean;
  onPlanReady: () => void;
};

export function DiagnosticPanel({ goalId, enabled, onPlanReady }: Props) {
  const t = useTranslations('goals');
  const apiErrorMessage = useApiErrorMessage();
  const diagnosticQuery = useDiagnosticQuery(goalId, enabled);
  const submitAnswer = useSubmitDiagnosticAnswerMutation(goalId);
  const [lastFeedback, setLastFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const session = diagnosticQuery.data;
  const currentItem =
    submitAnswer.data?.next_item ?? session?.current_item ?? null;
  const answeredCount =
    submitAnswer.data?.answered_count ?? session?.answered_count ?? 0;
  const requiredCount =
    submitAnswer.data?.required_question_count ??
    session?.required_question_count ??
    4;
  const sessionStatus =
    submitAnswer.data?.session_status ?? session?.session_status;
  const goalStatus = submitAnswer.data?.goal_status ?? session?.goal_status;

  useEffect(() => {
    if (goalStatus === 'plan_ready' || sessionStatus === 'completed') {
      onPlanReady();
    }
  }, [goalStatus, sessionStatus, onPlanReady]);

  const handleSubmitSuccess = (
    feedback: string | null | undefined,
    nextStatus: string
  ) => {
    setLastFeedback(feedback || null);
    if (nextStatus === 'plan_ready') {
      onPlanReady();
    }
  };

  // Completed before error: a late 422 must not hide the success state (DEF-T24-01).
  if (sessionStatus === 'completed' || goalStatus === 'plan_ready') {
    return (
      <div className="rounded-3xl bg-white p-6 shadow-sm">
        <h2 className="text-2xl">{t('phaseDiagnostic')}</h2>
        <p className="mt-3 text-[var(--muted)]">{t('diagnosticComplete')}</p>
        <CapabilityBlock session={session} />
      </div>
    );
  }

  if (diagnosticQuery.isPending) {
    return (
      <div className="rounded-3xl bg-white p-6 shadow-sm" aria-busy="true">
        <h2 className="text-2xl">{t('phaseDiagnostic')}</h2>
        <p className="mt-3 text-[var(--muted)]">{t('diagnosticLoading')}</p>
      </div>
    );
  }

  if (diagnosticQuery.isError) {
    return (
      <div className="rounded-3xl bg-white p-6 shadow-sm" role="alert">
        <h2 className="text-2xl">{t('phaseDiagnostic')}</h2>
        <p className="mt-3 text-red-800">
          {apiErrorMessage(diagnosticQuery.error)}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void diagnosticQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </div>
    );
  }

  if (!currentItem) {
    return (
      <div className="rounded-3xl bg-white p-6 shadow-sm">
        <h2 className="text-2xl">{t('phaseDiagnostic')}</h2>
        <p className="mt-3 text-[var(--muted)]">{t('diagnosticEmpty')}</p>
      </div>
    );
  }

  return (
    <div className="rounded-3xl bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-2xl">{t('phaseDiagnostic')}</h2>
        <p className="text-sm text-[var(--muted)]">
          {t('diagnosticProgress', {
            answered: answeredCount,
            required: requiredCount,
          })}
        </p>
      </div>

      <DiagnosticAnswerForm
        key={currentItem.question_id}
        item={currentItem}
        pending={submitAnswer.isPending}
        onSubmit={(answer) => {
          setError(null);
          submitAnswer.mutate(
            {
              question_id: currentItem.question_id,
              answer,
            },
            {
              onSuccess: (res) => {
                handleSubmitSuccess(res.result.feedback_short, res.goal_status);
              },
              onError: (err) => {
                setError(apiErrorMessage(err));
              },
            }
          );
        }}
      />

      {lastFeedback ? (
        <p className="mt-4 text-sm text-[var(--muted)]" role="status">
          <span className="font-medium">{t('diagnosticFeedback')}：</span>
          {lastFeedback}
        </p>
      ) : null}

      {error ? (
        <p className="mt-4 text-sm text-red-800" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

type AnswerPayload = {
  kind: string;
  option_id?: string | null;
  text?: string | null;
};

function DiagnosticAnswerForm({
  item,
  pending,
  onSubmit,
}: {
  item: DiagnosticItemPublic;
  pending: boolean;
  onSubmit: (answer: AnswerPayload) => void;
}) {
  const t = useTranslations('goals');
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [shortText, setShortText] = useState('');

  return (
    <>
      <p className="mt-2 text-sm text-[var(--muted)]">{item.skill_theme}</p>
      <p className="mt-4 text-lg leading-relaxed">{item.stem}</p>

      {item.item_type === 'mcq' && item.options ? (
        <fieldset className="mt-6 space-y-3">
          <legend className="sr-only">{item.stem}</legend>
          {item.options.map((opt) => (
            <label
              key={opt.id}
              className="flex cursor-pointer items-start gap-3 rounded-2xl border border-black/10 px-4 py-3 has-[:checked]:border-[var(--accent)] has-[:checked]:bg-[var(--accent)]/5"
            >
              <input
                type="radio"
                name={`diag-${item.question_id}`}
                value={opt.id}
                checked={selectedOption === opt.id}
                onChange={() => setSelectedOption(opt.id)}
                disabled={pending}
                className="mt-1"
              />
              <span>{opt.label}</span>
            </label>
          ))}
        </fieldset>
      ) : (
        <div className="mt-6">
          <label htmlFor="diag-short" className="sr-only">
            {t('diagnosticShortPlaceholder')}
          </label>
          <textarea
            id="diag-short"
            className="w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)]"
            rows={3}
            value={shortText}
            onChange={(e) => setShortText(e.target.value)}
            placeholder={t('diagnosticShortPlaceholder')}
            maxLength={2000}
            disabled={pending}
          />
        </div>
      )}

      <button
        type="button"
        className="mt-6 rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
        disabled={
          pending ||
          (item.item_type === 'mcq' ? !selectedOption : !shortText.trim())
        }
        onClick={() => {
          if (item.item_type === 'mcq') {
            if (!selectedOption) {
              return;
            }
            onSubmit({ kind: 'mcq', option_id: selectedOption });
            return;
          }
          const text = shortText.trim();
          if (!text) {
            return;
          }
          onSubmit({ kind: 'short_text', text });
        }}
      >
        {pending ? t('diagnosticSubmitting') : t('diagnosticSubmit')}
      </button>
    </>
  );
}

function CapabilityBlock({
  session,
}: {
  session: DiagnosticSessionResponse | undefined;
}) {
  const summary = session?.capability_summary;
  if (!summary) {
    return null;
  }
  return (
    <div className="mt-4 rounded-2xl bg-[var(--background)] p-4 text-sm">
      <p>{summary.narrative}</p>
      <p className="mt-2 text-[var(--muted)]">{summary.disclaimer}</p>
    </div>
  );
}
