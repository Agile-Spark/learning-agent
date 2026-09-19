'use client';

import { useEffect, useState } from 'react';
import { useTranslations } from 'next-intl';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useDiagnosticQuery,
  useFinishDiagnosticMutation,
  useSubmitDiagnosticAnswerMutation,
} from '@/lib/query/hooks';
import {
  type DiagnosticQuestion,
  followupQuestionText,
  questionAfterAnswer,
} from '@/lib/schemas/goals';

type Props = {
  goalId: string;
  openingText: string;
  enabled: boolean;
  onLeaveDiagnostic: (status: string) => void;
};

export function DiagnosticPanel({
  goalId,
  openingText,
  enabled,
  onLeaveDiagnostic,
}: Props) {
  const t = useTranslations('goals');
  const apiErrorMessage = useApiErrorMessage();
  const diagnosticQuery = useDiagnosticQuery(goalId, enabled);
  const submitAnswer = useSubmitDiagnosticAnswerMutation(goalId);
  const finishDiagnostic = useFinishDiagnosticMutation(goalId);
  const [answer, setAnswer] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [blankNote, setBlankNote] = useState(false);

  const session = diagnosticQuery.data;
  const answeredCount =
    submitAnswer.data?.answered_count ?? session?.answered_count ?? 0;
  const goalStatus =
    submitAnswer.data?.goal_status ??
    finishDiagnostic.data?.goal_status ??
    session?.goal_status;

  const serverQuestion: DiagnosticQuestion | null = submitAnswer.data
    ? questionAfterAnswer(submitAnswer.data)
    : (session?.current_question ?? null);
  const questionText = followupQuestionText(serverQuestion);

  useEffect(() => {
    if (goalStatus && goalStatus !== 'diagnosing') {
      onLeaveDiagnostic(goalStatus);
    }
  }, [goalStatus, onLeaveDiagnostic]);

  const pending = submitAnswer.isPending || finishDiagnostic.isPending;

  const onSubmit = () => {
    const text = answer.trim();
    if (!serverQuestion || !text) {
      setBlankNote(true);
      setError(null);
      return;
    }
    setBlankNote(false);
    setError(null);
    submitAnswer.mutate(
      {
        question_id: serverQuestion.question_id,
        answer: { kind: 'short_text', text },
      },
      {
        onSuccess: (res) => {
          setAnswer('');
          if (res.goal_status !== 'diagnosing') {
            onLeaveDiagnostic(res.goal_status);
            return;
          }
          if (!questionAfterAnswer(res)) {
            setError(t('followupMissing'));
          }
        },
        onError: (err) => {
          setError(apiErrorMessage(err));
        },
      }
    );
  };

  const onFinish = () => {
    setBlankNote(false);
    setError(null);
    finishDiagnostic.mutate(undefined, {
      onSuccess: (res) => {
        onLeaveDiagnostic(res.goal_status);
      },
      onError: (err) => {
        setError(apiErrorMessage(err));
      },
    });
  };

  return (
    <div className="rounded-3xl bg-white p-6 shadow-sm">
      <h2 className="text-2xl">{t('phaseDiagnostic')}</h2>
      <p className="mt-3 text-sm text-[var(--muted)]">{t('openingRecorded')}</p>
      <p className="mt-2 text-lg leading-relaxed">{openingText}</p>
      <p className="mt-3 text-sm text-[var(--muted)]">
        {t('diagnosticCounted', { count: answeredCount })}
      </p>
      <p className="mt-1 text-sm text-[var(--muted)]">
        {t('modelCannotFinish')}
      </p>

      {diagnosticQuery.isPending ? (
        <p className="mt-6 text-[var(--muted)]" role="status" aria-busy="true">
          {t('followupWaiting')}
        </p>
      ) : null}

      {diagnosticQuery.isError ? (
        <div className="mt-6" role="alert">
          <p className="text-red-800">
            {apiErrorMessage(diagnosticQuery.error) || t('followupMissing')}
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
      ) : null}

      {!diagnosticQuery.isPending &&
      !diagnosticQuery.isError &&
      !questionText ? (
        <div className="mt-6" role="alert">
          <p className="text-red-800">{t('followupMissing')}</p>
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
      ) : null}

      {questionText && serverQuestion ? (
        <form
          className="mt-6"
          onSubmit={(event) => {
            event.preventDefault();
            onSubmit();
          }}
        >
          <p className="text-lg leading-relaxed">{questionText}</p>
          <label htmlFor="diag-answer" className="sr-only">
            {t('diagnosticShortPlaceholder')}
          </label>
          <textarea
            id="diag-answer"
            className="mt-4 w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)]"
            rows={3}
            value={answer}
            onChange={(event) => {
              setAnswer(event.target.value);
              if (event.target.value.trim()) {
                setBlankNote(false);
              }
            }}
            placeholder={t('diagnosticShortPlaceholder')}
            maxLength={2000}
            disabled={pending}
          />
          {blankNote ? (
            <p className="mt-2 text-sm text-red-800" role="status">
              {t('blankNotCounted')}
            </p>
          ) : null}
          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="submit"
              className="rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
              disabled={pending}
            >
              {submitAnswer.isPending
                ? t('diagnosticSubmitting')
                : t('diagnosticSubmit')}
            </button>
            <button
              type="button"
              className="rounded-full border border-black/15 px-5 py-3 disabled:opacity-50"
              disabled={pending}
              onClick={onFinish}
            >
              {finishDiagnostic.isPending
                ? t('finishingGenerate')
                : t('finishAndGenerate')}
            </button>
          </div>
        </form>
      ) : null}

      {!questionText && !diagnosticQuery.isPending ? (
        <button
          type="button"
          className="mt-6 rounded-full border border-black/15 px-5 py-3 disabled:opacity-50"
          disabled={pending}
          onClick={onFinish}
        >
          {finishDiagnostic.isPending
            ? t('finishingGenerate')
            : t('finishAndGenerate')}
        </button>
      ) : null}

      {error ? (
        <p className="mt-4 text-sm text-red-800" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
