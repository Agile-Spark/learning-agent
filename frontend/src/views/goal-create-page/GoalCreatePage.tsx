'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth-gate-actions';
import { ChatConversation } from '@/components/chat-conversation';
import { GoalChatMessagePlugin } from '@/components/goal-chat-message-plugin';
import { GoalSyllabusTimeline } from '@/components/goal-syllabus';
import { PromptInput } from '@/components/prompt-input';
import { Link, usePathname, useRouter } from '@/i18n/navigation';
import { ApiError } from '@/lib/api/errors';
import {
  completeGoalTopic,
  confirmGoalSyllabus,
  createGoal,
  generateGoalSyllabus,
  getGoalCreationSession,
  saveGoalComposer,
  submitGoalConversationTurn,
} from '@/lib/api/goals';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import { useMeQuery } from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import type { GoalCreationSession } from '@/lib/schemas/goal-creation';
import {
  Alert,
  Button,
  Description,
  Input,
  Label,
  TextField,
} from '@heroui/react';

export function GoalCreatePage() {
  const t = useTranslations('goals');
  const tc = useTranslations('goals.creation');
  const pathname = usePathname();
  const router = useRouter();
  const params = useSearchParams();
  const apiErrorMessage = useApiErrorMessage();
  const meQuery = useMeQuery();
  const goalId = params.get('goal');
  const [session, setSession] = useState<GoalCreationSession | null>(null);
  const [composer, setComposer] = useState('');
  const [topicText, setTopicText] = useState('');
  const [loadPending, setLoadPending] = useState(Boolean(goalId));
  const [submitPending, setSubmitPending] = useState(false);
  const [savePending, setSavePending] = useState(false);
  const [topicPending, setTopicPending] = useState(false);
  const [generationPending, setGenerationPending] = useState(false);
  const [confirmPending, setConfirmPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [topicError, setTopicError] = useState<string | null>(null);
  const [sessionRefreshError, setSessionRefreshError] = useState<string | null>(
    null
  );
  const idempotencyRef = useRef<string | null>(null);
  const followupKeyRef = useRef<string | null>(null);
  const lastSubmittedFollowupRef = useRef<string | null>(null);
  const topicKeyRef = useRef<string | null>(null);
  const generationKeyRef = useRef<{
    regenerate: boolean;
    key: string;
  } | null>(null);
  const confirmKeyRef = useRef<string | null>(null);
  const revisionRef = useRef(0);
  const composerRef = useRef(composer);
  const loadSessionRef = useRef<(id: string) => Promise<void>>(async () => {});
  composerRef.current = composer;

  const loadSession = useCallback(
    async (id: string) => {
      setLoadPending(true);
      setError(null);
      try {
        const restored = await getGoalCreationSession(id);
        setSession(restored);
        setSessionRefreshError(null);
        // A failed run has no in-flight work. Drop the previous key so a
        // retry creates a new conversation turn instead of replaying the
        // idempotent request that already failed in the worker.
        if (restored.agent_phase === 'error' || !restored.in_flight_run_id) {
          followupKeyRef.current = null;
        }
        const failedSubmittedText = lastSubmittedFollowupRef.current;
        const latestUserText = [...restored.turns]
          .reverse()
          .find((turn) => turn.role === 'user')?.content;
        setComposer(
          restored.agent_phase === 'error' &&
            restored.composer === (failedSubmittedText || latestUserText)
            ? ''
            : restored.composer
        );
        lastSubmittedFollowupRef.current = null;
        revisionRef.current = restored.composer_revision;
        if (restored.goal_phase !== 'pending_confirmation') {
          router.replace(`/goals/${id}`);
        }
      } catch (cause) {
        const message = apiErrorMessage(cause) || t('loadError');
        setSessionRefreshError(message);
        setError(message);
      } finally {
        setLoadPending(false);
      }
    },
    [apiErrorMessage, router, t]
  );
  loadSessionRef.current = loadSession;

  useEffect(() => {
    if (meQuery.isSuccess && goalId) {
      void loadSessionRef.current(goalId);
    }
  }, [goalId, meQuery.isSuccess]);

  useEffect(() => {
    if (!goalId || !session || loadPending || composer === session.composer) {
      return;
    }
    const timer = window.setTimeout(() => {
      setSavePending(true);
      void saveGoalComposer(goalId, composerRef.current, revisionRef.current)
        .then((saved) => {
          revisionRef.current = saved.composer_revision;
          setSession((current) =>
            current
              ? {
                  ...current,
                  composer: saved.composer,
                  composer_revision: saved.composer_revision,
                }
              : current
          );
          setSaveError(null);
        })
        .catch((cause) =>
          setSaveError(apiErrorMessage(cause) || tc('saveError'))
        )
        .finally(() => setSavePending(false));
    }, 500);
    return () => window.clearTimeout(timer);
  }, [apiErrorMessage, composer, goalId, loadPending, session, tc]);

  const sendFirstMessage = useCallback(async () => {
    const text = composer.trim();
    if (!text || submitPending || goalId) {
      return;
    }
    setSubmitPending(true);
    setError(null);
    idempotencyRef.current ??= crypto.randomUUID();
    try {
      const goal = await createGoal(
        { raw_text: text },
        { headers: { 'Idempotency-Key': idempotencyRef.current } }
      );
      setLoadPending(true);
      router.replace(`/goals/create?goal=${encodeURIComponent(goal.id)}`);
    } catch (cause) {
      setError(apiErrorMessage(cause) || tc('sendError'));
    } finally {
      setSubmitPending(false);
    }
  }, [apiErrorMessage, composer, goalId, router, submitPending, tc]);

  const sendFollowupMessage = useCallback(async () => {
    const text = composer.trim();
    if (
      !text ||
      !goalId ||
      !session ||
      submitPending ||
      session.in_flight_run_id
    ) {
      return;
    }
    setSubmitPending(true);
    setError(null);
    lastSubmittedFollowupRef.current = text;
    followupKeyRef.current ??= crypto.randomUUID();
    try {
      const kind = session.current_draft_version
        ? 'outline_adjustment'
        : 'clarification';
      await submitGoalConversationTurn(goalId, kind, text, {
        headers: { 'Idempotency-Key': followupKeyRef.current },
      });
      followupKeyRef.current = null;
      setComposer('');
      await loadSession(goalId);
    } catch (cause) {
      setError(apiErrorMessage(cause) || tc('sendError'));
    } finally {
      setSubmitPending(false);
    }
  }, [
    apiErrorMessage,
    composer,
    goalId,
    loadSession,
    session,
    submitPending,
    tc,
  ]);

  const submitTopic = useCallback(async () => {
    if (!goalId || !session?.topic_completion_available || topicPending) {
      return;
    }
    setTopicPending(true);
    setTopicError(null);
    topicKeyRef.current ??= crypto.randomUUID();
    try {
      await completeGoalTopic(goalId, topicText, {
        headers: { 'Idempotency-Key': topicKeyRef.current },
      });
      topicKeyRef.current = null;
      setTopicText('');
      await loadSession(goalId);
    } catch (cause) {
      if (cause instanceof ApiError) {
        if (cause.code === 'INVALID_TOPIC_TEXT') {
          setTopicError(tc('topicInvalid'));
        } else if (cause.code === 'TOPIC_UNRECOGNIZED') {
          setTopicError(tc('topicUnrecognized'));
        } else if (cause.code === 'TOPIC_EXTRACTOR_UNAVAILABLE') {
          setTopicError(tc('topicUnavailable'));
        } else if (
          cause.code === 'TOPIC_COMPLETION_USED' ||
          cause.code === 'STATE_TRANSITION_DENIED'
        ) {
          await loadSession(goalId);
          setError(tc('topicNoLongerAvailable'));
        } else {
          setTopicError(apiErrorMessage(cause));
        }
      } else {
        setTopicError(apiErrorMessage(cause));
      }
    } finally {
      setTopicPending(false);
    }
  }, [
    apiErrorMessage,
    goalId,
    loadSession,
    session,
    tc,
    topicPending,
    topicText,
  ]);

  const requestSyllabus = useCallback(async () => {
    if (!goalId || !session || generationPending || session.in_flight_run_id) {
      return;
    }
    const regenerate = Boolean(session.current_draft_version);
    if (regenerate && session.adjustment.remaining === 0) {
      return;
    }
    setGenerationPending(true);
    setError(null);
    if (
      !generationKeyRef.current ||
      generationKeyRef.current.regenerate !== regenerate
    ) {
      generationKeyRef.current = { regenerate, key: crypto.randomUUID() };
    }
    try {
      await generateGoalSyllabus(goalId, regenerate, {
        headers: { 'Idempotency-Key': generationKeyRef.current.key },
        retryOfRequestId: regenerate
          ? null
          : session.retryable_generation_request_id,
      });
      generationKeyRef.current = null;
      await loadSession(goalId);
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === 'TOPIC_REQUIRED') {
        setError(
          tc(
            session.topic_completion_available
              ? 'topicRequired'
              : session.clarification.remaining > 0
                ? 'topicInConversation'
                : 'topicRequired'
          )
        );
      } else {
        setError(apiErrorMessage(cause) || tc('generationError'));
      }
    } finally {
      setGenerationPending(false);
    }
  }, [apiErrorMessage, generationPending, goalId, loadSession, session, tc]);

  const confirmSyllabus = useCallback(async () => {
    const version = session?.current_draft_version;
    if (
      !goalId ||
      !version ||
      !session?.draft ||
      session.in_flight_run_id ||
      confirmPending
    ) {
      return;
    }
    setConfirmPending(true);
    setError(null);
    confirmKeyRef.current ??= crypto.randomUUID();
    try {
      await confirmGoalSyllabus(goalId, version, {
        headers: { 'Idempotency-Key': confirmKeyRef.current },
      });
      confirmKeyRef.current = null;
      router.replace(`/goals/${goalId}`);
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === 'VERSION_CONFLICT') {
        confirmKeyRef.current = null;
        await loadSession(goalId);
        setError(tc('versionChanged'));
      } else {
        setError(apiErrorMessage(cause) || tc('confirmError'));
      }
    } finally {
      setConfirmPending(false);
    }
  }, [
    apiErrorMessage,
    confirmPending,
    goalId,
    loadSession,
    router,
    session,
    tc,
  ]);

  useEffect(() => {
    if (!goalId || !session?.in_flight_run_id) {
      return;
    }
    // Keep polling after a transient refresh failure. A one-shot timeout can
    // leave the page stuck on “replying” forever when the API restarts.
    const timer = window.setInterval(
      () => void loadSessionRef.current(goalId),
      1500
    );
    return () => window.clearInterval(timer);
  }, [goalId, session?.in_flight_run_id]);

  if (meQuery.isPending) {
    return (
      <section className="py-16" role="status" aria-busy="true">
        {t('loading')}
      </section>
    );
  }
  if (meQuery.isError && isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-12">
        <h1 className="text-3xl font-semibold">{tc('title')}</h1>
        <AuthGateActions returnPath={pathname} className="mt-8" />
      </section>
    );
  }
  if (meQuery.isError) {
    return (
      <section role="alert" className="py-12">
        {apiErrorMessage(meQuery.error)}
      </section>
    );
  }

  const turns = [...(session?.turns ?? [])].sort(
    (left, right) => left.seq - right.seq
  );
  const lastAssistantId = [...turns]
    .reverse()
    .find((turn) => turn.role === 'assistant')?.turn_id;
  const draft = session?.draft ?? null;
  const canRequestSyllabus =
    session &&
    !draft &&
    (Boolean(session.retryable_generation_request_id) ||
      (session.agent_phase !== 'error' &&
        (session.agent_phase === 'ready_to_generate' ||
          session.clarification.used >= session.clarification.warning_at)));

  return (
    <section className="mx-auto max-w-4xl py-8">
      <Link href="/goals" className="text-sm font-medium text-accent">
        ← {t('backToList')}
      </Link>
      <h1 className="mt-5 text-3xl font-semibold">{tc('title')}</h1>
      <p className="mt-2 text-muted">{tc('intro')}</p>
      {loadPending ? (
        <div className="mt-8" role="status" aria-busy="true">
          {tc('restoring')}
        </div>
      ) : null}
      {error ? (
        <Alert className="mt-6" status="danger">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>{error}</Alert.Description>
          </Alert.Content>
        </Alert>
      ) : null}
      {error && goalId ? (
        <Button
          className="mt-3"
          variant="secondary"
          onPress={() => void loadSession(goalId)}
        >
          {t('retry')}
        </Button>
      ) : null}
      {!goalId && !loadPending ? (
        <div
          className="mt-8 flex flex-wrap gap-2"
          aria-label={tc('suggestions')}
        >
          {[
            t('dashboard.suggestion1'),
            t('dashboard.suggestion2'),
            t('dashboard.suggestion3'),
          ].map((suggestion) => (
            <Button
              key={suggestion}
              variant="secondary"
              onPress={() => setComposer(suggestion)}
            >
              {suggestion}
            </Button>
          ))}
        </div>
      ) : null}
      {session && !loadPending ? (
        <>
          <div className="mt-6" aria-live="polite">
            <p>
              {tc('clarificationRemaining', {
                remaining: session.clarification.remaining,
              })}
            </p>
            <p>
              {tc('adjustmentRemaining', {
                remaining: session.adjustment.remaining,
              })}
            </p>
          </div>
          <ChatConversation className="mt-6 max-h-[min(60vh,42rem)]">
            <ChatConversation.Content>
              {turns.map((turn) => (
                <GoalChatMessagePlugin
                  key={turn.turn_id}
                  turn={turn}
                  syllabus={turn.turn_id === lastAssistantId ? draft : null}
                />
              ))}
              <ChatConversation.ScrollAnchor />
            </ChatConversation.Content>
            <ChatConversation.ScrollButton />
          </ChatConversation>
          {!lastAssistantId && draft ? (
            <GoalSyllabusTimeline syllabus={draft} />
          ) : null}
          {session.current_question ? (
            <p className="mt-4 text-sm">{session.current_question}</p>
          ) : null}
          {session.agent_phase === 'error' ? (
            <p className="mt-4 text-sm text-danger" role="alert">
              {session.error_code === 'TOPIC_REQUIRED'
                ? tc('topicRequired')
                : session.error_code === 'MODEL_REPAIR_EXHAUSTED'
                  ? tc('agentRepairExhausted')
                  : tc('agentError')}
            </p>
          ) : null}
          {sessionRefreshError && session.in_flight_run_id ? (
            <p className="mt-2 text-sm text-danger" role="alert">
              {sessionRefreshError}
            </p>
          ) : null}
          {canRequestSyllabus || (draft && session.adjustment.remaining > 0) ? (
            <Button
              className="mt-5"
              variant={canRequestSyllabus ? 'primary' : 'secondary'}
              isDisabled={
                generationPending ||
                topicPending ||
                Boolean(session.in_flight_run_id)
              }
              onPress={() => void requestSyllabus()}
            >
              {generationPending
                ? tc('generating')
                : draft
                  ? tc('regenerate')
                  : session.retryable_generation_request_id
                    ? tc('retryGeneration')
                    : tc('generate')}
            </Button>
          ) : null}
          {draft ? (
            <Button
              className="mt-5 ml-3"
              variant="primary"
              isDisabled={
                confirmPending ||
                generationPending ||
                Boolean(session.in_flight_run_id)
              }
              onPress={() => void confirmSyllabus()}
            >
              {confirmPending ? tc('confirming') : tc('confirm')}
            </Button>
          ) : null}
          {session.topic_completion_available ? (
            <div className="mt-6 space-y-3">
              <TextField
                value={topicText}
                onChange={setTopicText}
                isDisabled={topicPending}
                fullWidth
              >
                <Label>{tc('topicLabel')}</Label>
                <Input placeholder={tc('topicPlaceholder')} />
                <Description>{tc('topicDescription')}</Description>
              </TextField>
              {topicError ? (
                <p role="alert" className="text-sm text-danger">
                  {topicError}
                </p>
              ) : null}
              <Button
                variant="primary"
                isDisabled={topicPending}
                onPress={() => void submitTopic()}
              >
                {topicPending ? tc('topicSubmitting') : tc('topicSubmit')}
              </Button>
            </div>
          ) : null}
          {saveError ? (
            <p className="mt-3 text-sm text-danger" role="alert">
              {saveError}
            </p>
          ) : null}
          {savePending ? (
            <p className="mt-3 text-sm text-muted" role="status">
              {tc('saving')}
            </p>
          ) : null}
        </>
      ) : null}
      {!loadPending && (!goalId || session) ? (
        <div className="mt-8">
          <PromptInput
            value={composer}
            onValueChange={setComposer}
            onSubmit={() =>
              void (goalId ? sendFollowupMessage() : sendFirstMessage())
            }
            status={submitPending ? 'submitted' : 'ready'}
            isDisabled={
              submitPending ||
              topicPending ||
              generationPending ||
              confirmPending ||
              (Boolean(goalId) &&
                (!session ||
                  Boolean(session.in_flight_run_id) ||
                  (session.current_draft_version
                    ? session.adjustment.remaining === 0
                    : session.clarification.remaining === 0)))
            }
          >
            <PromptInput.Shell>
              <PromptInput.Content>
                <PromptInput.TextArea
                  placeholder={
                    goalId ? tc('messagePlaceholder') : tc('placeholder')
                  }
                />
              </PromptInput.Content>
              <PromptInput.Toolbar>
                <PromptInput.ToolbarEnd>
                  <PromptInput.Send />
                </PromptInput.ToolbarEnd>
              </PromptInput.Toolbar>
            </PromptInput.Shell>
          </PromptInput>
          {goalId && (submitPending || session?.in_flight_run_id) ? (
            <p className="mt-2 text-sm text-muted">{tc('turnsPending')}</p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
