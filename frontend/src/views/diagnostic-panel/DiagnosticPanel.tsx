'use client';

import { useEffect, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { LiveText, StreamFailure } from '@/components/live-text';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useDiagnosticFollowupMutation,
  useDiagnosticQuery,
  useSubmitDiagnosticAnswerMutation,
} from '@/lib/query/hooks';
import {
  followupQuestionText,
  questionAfterAnswer,
  visibleDiagnosticQuestion,
} from '@/lib/schemas/goals';
import { Alert, Button, Card, Label, TextArea, TextField } from '@heroui/react';

type Props = {
  goalId: string;
  openingText: string;
  enabled: boolean;
  onLeaveDiagnostic: (status: string) => void;
  onBeginGenerate: () => void;
  generatePending?: boolean;
  generateError?: string | null;
};

export function DiagnosticPanel({
  goalId,
  openingText,
  enabled,
  onLeaveDiagnostic,
  onBeginGenerate,
  generatePending = false,
  generateError = null,
}: Props) {
  const t = useTranslations('goals');
  const apiErrorMessage = useApiErrorMessage();
  const diagnosticQuery = useDiagnosticQuery(goalId, enabled);
  const submitAnswer = useSubmitDiagnosticAnswerMutation(goalId);
  const followup = useDiagnosticFollowupMutation(goalId);
  const [answer, setAnswer] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [blankNote, setBlankNote] = useState(false);
  const [stemDraft, setStemDraft] = useState<string | null>(null);
  const [followupFailed, setFollowupFailed] = useState(false);
  const followupStartedRef = useRef(false);

  const session = diagnosticQuery.data;
  const answeredCount =
    submitAnswer.data?.answered_count ?? session?.answered_count ?? 0;
  const goalStatus = submitAnswer.data?.goal_status ?? session?.goal_status;

  const serverQuestion = visibleDiagnosticQuestion({
    sessionQuestion: session?.current_question,
    answer: submitAnswer.data,
  });
  const questionText = followupQuestionText(serverQuestion);

  useEffect(() => {
    if (goalStatus && goalStatus !== 'diagnosing') {
      onLeaveDiagnostic(goalStatus);
    }
  }, [goalStatus, onLeaveDiagnostic]);

  const pending =
    submitAnswer.isPending || followup.isPending || generatePending;

  const runFollowup = () => {
    queueMicrotask(() => {
      setFollowupFailed(false);
      setStemDraft('');
    });
    followup.mutate(
      {
        onVisible: (fields) => {
          setStemDraft(fields.question || fields.text);
        },
      },
      {
        onSuccess: () => {
          setStemDraft(null);
        },
        onError: () => {
          setStemDraft(null);
          setFollowupFailed(true);
        },
      }
    );
  };

  useEffect(() => {
    if (!enabled || !session || session.goal_status !== 'diagnosing') {
      return;
    }
    if (
      questionText ||
      followupFailed ||
      followup.isPending ||
      stemDraft !== null
    ) {
      return;
    }
    if (followupStartedRef.current) {
      return;
    }
    followupStartedRef.current = true;
    runFollowup();
    // eslint-disable-next-line @eslint-react/exhaustive-deps
  }, [enabled, session, questionText, followupFailed]);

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
            followupStartedRef.current = false;
            setFollowupFailed(false);
            setError(null);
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
    onBeginGenerate();
  };

  return (
    <Card>
      <h2 className="text-2xl">{t('phaseDiagnostic')}</h2>
      <p className="mt-3 text-sm text-muted">{t('openingRecorded')}</p>
      <p className="mt-2 text-lg leading-relaxed">{openingText}</p>
      <p className="mt-3 text-sm text-muted">
        {t('diagnosticCounted', { count: answeredCount })}
      </p>
      <p className="mt-1 text-sm text-muted">{t('modelCannotFinish')}</p>

      {diagnosticQuery.isPending ? (
        <p className="mt-6 text-muted" role="status" aria-busy="true">
          {t('followupWaiting')}
        </p>
      ) : null}

      {diagnosticQuery.isError ? (
        <div className="mt-6" role="alert">
          <p className="text-red-800">
            {apiErrorMessage(diagnosticQuery.error) || t('followupMissing')}
          </p>
          <Button
            className="mt-4"
            variant="secondary"
            onPress={() => void diagnosticQuery.refetch()}
          >
            {t('retry')}
          </Button>
        </div>
      ) : null}

      {!diagnosticQuery.isPending &&
      !diagnosticQuery.isError &&
      !questionText &&
      stemDraft !== null ? (
        <div className="mt-6" aria-busy="true">
          <LiveText text={stemDraft} active />
        </div>
      ) : null}

      {!diagnosticQuery.isPending &&
      !diagnosticQuery.isError &&
      !questionText &&
      followupFailed ? (
        <div className="mt-6">
          <StreamFailure
            onRetry={() => {
              followupStartedRef.current = false;
              runFollowup();
            }}
          />
        </div>
      ) : null}

      {!diagnosticQuery.isPending &&
      !diagnosticQuery.isError &&
      !questionText &&
      stemDraft === null &&
      !followupFailed &&
      !followup.isPending ? (
        <div className="mt-6" role="status">
          <p className="text-muted">{t('followupWaiting')}</p>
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
          <TextField
            fullWidth
            className="mt-4"
            isDisabled={pending}
            value={answer}
            onChange={(value) => {
              setAnswer(value);
              if (value.trim()) {
                setBlankNote(false);
              }
            }}
          >
            <Label className="sr-only">{t('diagnosticShortPlaceholder')}</Label>
            <TextArea
              id="diag-answer"
              rows={3}
              placeholder={t('diagnosticShortPlaceholder')}
              maxLength={2000}
            />
          </TextField>
          {blankNote ? (
            <p className="mt-2 text-sm text-red-800" role="status">
              {t('blankNotCounted')}
            </p>
          ) : null}
          <div className="mt-4 flex flex-wrap gap-3">
            <Button
              type="submit"
              isDisabled={pending}
              isPending={submitAnswer.isPending}
            >
              {submitAnswer.isPending
                ? t('diagnosticSubmitting')
                : t('diagnosticSubmit')}
            </Button>
            <Button
              type="button"
              variant="secondary"
              isDisabled={pending}
              isPending={generatePending}
              onPress={onFinish}
            >
              {generatePending
                ? t('finishingGenerate')
                : t('finishAndGenerate')}
            </Button>
          </div>
        </form>
      ) : null}

      {!questionText &&
      !diagnosticQuery.isPending &&
      stemDraft === null &&
      !followupFailed ? (
        <Button
          className="mt-6"
          variant="secondary"
          isDisabled={pending}
          isPending={generatePending}
          onPress={onFinish}
        >
          {generatePending ? t('finishingGenerate') : t('finishAndGenerate')}
        </Button>
      ) : null}

      {error || generateError ? (
        <Alert className="mt-4" status="danger">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>{error || generateError}</Alert.Description>
          </Alert.Content>
        </Alert>
      ) : null}
    </Card>
  );
}
