'use client';

import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import {
  AnimatePresence,
  domAnimation,
  LazyMotion,
  m,
  useReducedMotion,
} from 'motion/react';
import { AuthGateActions } from '@/components/auth-gate-actions';
import { ChatConversation } from '@/components/chat-conversation';
import { ChatLoader } from '@/components/chat-loader';
import { ChatMessage } from '@/components/chat-message';
import { ChevronLeft } from '@/components/icons';
import { Markdown, StreamMarkdown } from '@/components/markdown';
import type { ChatStatus } from '@/components/prompt-input';
import { PromptInput } from '@/components/prompt-input';
import { PromptSuggestion } from '@/components/prompt-suggestion';
import { TextShimmer } from '@/components/text-shimmer';
import { usePathname, useRouter } from '@/i18n/navigation';
import {
  finishDiagnostic,
  getDiagnostic,
  getGoal,
  postDiagnosticFollowup,
  submitDiagnosticAnswer,
} from '@/lib/api/goals';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import { useCreateGoalMutation, useMeQuery } from '@/lib/query/hooks';
import { queryKeys } from '@/lib/query/keys';
import { isUnauthenticated } from '@/lib/query/retry';
import {
  type DiagnosticQuestion,
  diagnosticQuotaReached,
  followupQuestionText,
} from '@/lib/schemas/goals';
import {
  type DraftSnapshot,
  goalSearchHref,
  isDashboardDraftStatus,
  mergeRestoredThread,
  readDraftSnapshot,
  readGoalParam,
  settledMessages,
  writeDraftSnapshot,
} from '@/views/goals-dashboard/draft-session';
import {
  ArrowUp,
  CirclePlus,
  LayoutHeaderCellsLargeThunderbolt,
  Microphone,
  Text,
} from '@gravity-ui/icons';
import { Button } from '@heroui/react';
import { useQueryClient } from '@tanstack/react-query';

type ThreadMessage = {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  pending?: boolean;
  streaming?: boolean;
};

const SUGGESTION_ICONS = [
  LayoutHeaderCellsLargeThunderbolt,
  Text,
  CirclePlus,
] as const;

const EASE_OUT = [0.22, 1, 0.36, 1] as const;

function newMessageId(prefix: string): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return `${prefix}_${crypto.randomUUID()}`;
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

export function GoalsDashboard() {
  const t = useTranslations('goals');
  const tGate = useTranslations('gate');
  const apiErrorMessage = useApiErrorMessage();
  const pathname = usePathname();
  const router = useRouter();
  const reactId = useId();
  const reduceMotion = useReducedMotion();

  const [value, setValue] = useState('');
  const [status, setStatus] = useState<ChatStatus>('ready');
  const [chatStarted, setChatStarted] = useState(false);
  const [goalId, setGoalId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ThreadMessage[]>([]);
  const [stickEpoch, setStickEpoch] = useState(0);
  const [currentQuestion, setCurrentQuestion] =
    useState<DiagnosticQuestion | null>(null);
  const [answeredCount, setAnsweredCount] = useState(0);
  const [requiredCount, setRequiredCount] = useState<number | null>(null);
  const [quotaReached, setQuotaReached] = useState(false);
  const [confirmPending, setConfirmPending] = useState(false);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [dismissedGoalId, setDismissedGoalId] = useState<string | null>(null);
  const [restoreError, setRestoreError] = useState<string | null>(null);
  const [restoreEpoch, setRestoreEpoch] = useState(0);

  const searchParams = useSearchParams();
  const urlGoalId = readGoalParam(searchParams);
  const [trackedUrlGoalId, setTrackedUrlGoalId] = useState<string | null>(
    urlGoalId
  );
  const interactionRef = useRef(0);
  const goalIdRef = useRef<string | null>(null);
  const messagesRef = useRef<ThreadMessage[]>([]);
  const forceResumeRef = useRef(false);
  const currentQuestionRef = useRef<DiagnosticQuestion | null>(null);
  currentQuestionRef.current = currentQuestion;
  goalIdRef.current = goalId;
  messagesRef.current = messages;
  if (trackedUrlGoalId !== urlGoalId) {
    setTrackedUrlGoalId(urlGoalId);
    if (trackedUrlGoalId && !urlGoalId) {
      interactionRef.current += 1;
      setValue('');
      setStatus('ready');
      setChatStarted(false);
      setGoalId(null);
      setMessages([]);
      setCurrentQuestion(null);
      setAnsweredCount(0);
      setRequiredCount(null);
      setQuotaReached(false);
      setConfirmPending(false);
      setConfirmError(null);
      setRestoreError(null);
      setDismissedGoalId(null);
    } else if (urlGoalId && dismissedGoalId === urlGoalId) {
      setDismissedGoalId(null);
    }
  }
  const leavingDraft = Boolean(trackedUrlGoalId && !urlGoalId);
  const inConversation =
    !leavingDraft &&
    (chatStarted || (Boolean(urlGoalId) && dismissedGoalId !== urlGoalId));

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const createMutation = useCreateGoalMutation();
  const queryClient = useQueryClient();

  const suggestions = [
    t('dashboard.suggestion1'),
    t('dashboard.suggestion2'),
    t('dashboard.suggestion3'),
  ];

  const transition = reduceMotion
    ? { duration: 0 }
    : { duration: 0.45, ease: EASE_OUT };
  const layoutTransition = reduceMotion
    ? { duration: 0 }
    : { type: 'spring' as const, stiffness: 320, damping: 34, mass: 0.85 };

  const appendAssistant = useCallback((text: string) => {
    setMessages((prev) => [
      ...prev.filter((m) => !m.pending && !m.streaming),
      { id: newMessageId('a'), role: 'assistant', text },
    ]);
  }, []);

  const beginStreamingAssistant = useCallback(() => {
    const id = newMessageId('a');
    setMessages((prev) => [
      ...prev.filter((m) => !m.pending && !m.streaming),
      {
        id,
        role: 'assistant',
        text: '',
        pending: true,
        streaming: true,
      },
    ]);
    return id;
  }, []);

  const patchStreamingAssistant = useCallback((id: string, text: string) => {
    const next = text.trim();
    if (!next) {
      return;
    }
    setMessages((prev) =>
      prev.map((message) =>
        message.id === id
          ? {
              ...message,
              text: next,
              pending: false,
              streaming: true,
            }
          : message
      )
    );
    setStickEpoch((epoch) => epoch + 1);
  }, []);

  const finishStreamingAssistant = useCallback(
    (id: string, text: string | null) => {
      const next = text?.trim() ?? '';
      if (!next) {
        setMessages((prev) => prev.filter((message) => message.id !== id));
        return;
      }
      setMessages((prev) =>
        prev.map((message) =>
          message.id === id
            ? {
                ...message,
                text: next,
                pending: false,
                streaming: false,
              }
            : message
        )
      );
      setStickEpoch((epoch) => epoch + 1);
    },
    []
  );

  const setPendingAssistant = useCallback(() => {
    setMessages((prev) => [
      ...prev.filter((m) => !m.pending && !m.streaming),
      {
        id: `${reactId}-pending`,
        role: 'assistant',
        text: '',
        pending: true,
      },
    ]);
  }, [reactId]);

  const clearPendingAssistant = useCallback(() => {
    setMessages((prev) =>
      prev.filter((m) => !(m.pending && !m.streaming && !m.text))
    );
  }, []);

  const applyQuotaState = useCallback(
    (input: {
      answered_count: number;
      required_question_count?: number | null;
      session_status?: 'in_progress' | 'completed' | null;
      current_question?: DiagnosticQuestion | null;
    }) => {
      setAnsweredCount(input.answered_count);
      if (typeof input.required_question_count === 'number') {
        setRequiredCount(input.required_question_count);
      }
      const reached = diagnosticQuotaReached(input);
      setQuotaReached(reached);
      if (reached) {
        setCurrentQuestion(null);
      }
      return reached;
    },
    []
  );

  const requestNextQuestion = useCallback(
    async (id: string) => {
      const epoch = interactionRef.current;
      const stillHere = () => epoch === interactionRef.current;
      const streamId = beginStreamingAssistant();
      setStatus('streaming');
      try {
        const session = await postDiagnosticFollowup(id, {
          onVisible: (fields) => {
            if (!stillHere()) {
              return;
            }
            patchStreamingAssistant(
              streamId,
              fields.question || fields.text || ''
            );
          },
        });
        if (!stillHere()) {
          return;
        }
        const question = session.current_question;
        const text = followupQuestionText(question);
        const reached = applyQuotaState({
          answered_count: session.answered_count,
          required_question_count: session.required_question_count,
          session_status: session.session_status,
          current_question: question,
        });
        if (!stillHere()) {
          return;
        }
        if (reached || !text || !question) {
          finishStreamingAssistant(streamId, null);
          setQuotaReached(true);
          setCurrentQuestion(null);
          appendAssistant(t('dashboard.quotaReachedHint'));
          setStatus('ready');
          return;
        }
        setCurrentQuestion(question);
        finishStreamingAssistant(streamId, text);
        setStatus('ready');
      } catch (err) {
        if (!stillHere()) {
          return;
        }
        finishStreamingAssistant(streamId, null);
        appendAssistant(apiErrorMessage(err) || t('followupMissing'));
        setStatus('error');
        window.setTimeout(() => {
          if (stillHere()) {
            setStatus('ready');
          }
        }, 400);
      }
    },
    [
      apiErrorMessage,
      appendAssistant,
      applyQuotaState,
      beginStreamingAssistant,
      finishStreamingAssistant,
      patchStreamingAssistant,
      t,
    ]
  );

  const requestNextQuestionRef = useRef(requestNextQuestion);
  requestNextQuestionRef.current = requestNextQuestion;

  const resetThread = useCallback(() => {
    setValue('');
    setStatus('ready');
    setChatStarted(false);
    setGoalId(null);
    setMessages([]);
    setCurrentQuestion(null);
    setAnsweredCount(0);
    setRequiredCount(null);
    setQuotaReached(false);
    setConfirmPending(false);
    setConfirmError(null);
    setRestoreError(null);
  }, []);

  const handleBack = useCallback(() => {
    interactionRef.current += 1;
    resetThread();
    if (urlGoalId) {
      setDismissedGoalId(urlGoalId);
      router.push(pathname);
    }
  }, [pathname, resetThread, router, urlGoalId]);

  useEffect(() => {
    if (!goalId || typeof window === 'undefined') {
      return;
    }
    const messagesToSave = settledMessages(messages);
    if (messagesToSave.length === 0 && !value) {
      return;
    }
    const snapshot: DraftSnapshot = {
      version: 1,
      goalId,
      messages: messagesToSave,
      currentQuestion,
      answeredCount,
      requiredCount,
      quotaReached,
      composer: value,
    };
    try {
      writeDraftSnapshot(window.sessionStorage, snapshot);
    } catch {
      // The goal id in the URL can still reopen this step.
    }
  }, [
    answeredCount,
    currentQuestion,
    goalId,
    messages,
    quotaReached,
    requiredCount,
    value,
  ]);

  useEffect(() => {
    if (!authenticated || !urlGoalId) {
      return;
    }
    const forced = forceResumeRef.current;
    forceResumeRef.current = false;
    if (
      !forced &&
      goalIdRef.current === urlGoalId &&
      messagesRef.current.some((message) => message.text.trim())
    ) {
      return;
    }

    const epoch = interactionRef.current;
    const stored =
      typeof window === 'undefined'
        ? null
        : readDraftSnapshot(window.sessionStorage, urlGoalId);
    const liveMessages = settledMessages(messagesRef.current);
    const baseMessages =
      liveMessages.length > 0 ? liveMessages : (stored?.messages ?? []);
    if (liveMessages.length === 0 && stored) {
      setChatStarted(true);
      setGoalId(urlGoalId);
      setMessages(stored.messages);
      setCurrentQuestion(stored.currentQuestion);
      setAnsweredCount(stored.answeredCount);
      setRequiredCount(stored.requiredCount);
      setQuotaReached(stored.quotaReached);
      setValue(stored.composer);
      setStatus('ready');
      setRestoreError(null);
    } else if (liveMessages.length === 0) {
      setChatStarted(true);
      setGoalId(urlGoalId);
      setRestoreError(null);
    }

    let cancelled = false;
    void (async () => {
      try {
        const goal = await getGoal(urlGoalId);
        if (cancelled || epoch !== interactionRef.current) {
          return;
        }
        if (!isDashboardDraftStatus(goal.status)) {
          router.replace(`/goals/${goal.id}`);
          return;
        }
        let session = null;
        try {
          session = await getDiagnostic(urlGoalId);
        } catch {
          session = null;
        }
        if (cancelled || epoch !== interactionRef.current) {
          return;
        }
        const reached = session
          ? diagnosticQuotaReached({
              answered_count: session.answered_count,
              required_question_count: session.required_question_count,
              session_status: session.session_status,
              current_question: session.current_question,
            })
          : (stored?.quotaReached ?? false);
        const question = reached ? null : (session?.current_question ?? null);
        const merged = mergeRestoredThread({
          cached: baseMessages,
          rawText: goal.raw_text,
          createdAck: t('dashboard.createdAck', { text: goal.raw_text }),
          question,
          quotaReached: reached,
          quotaHint: t('dashboard.quotaReachedHint'),
        });
        setChatStarted(true);
        setGoalId(urlGoalId);
        setMessages(merged.messages);
        setCurrentQuestion(merged.currentQuestion);
        if (session) {
          setAnsweredCount(session.answered_count);
          if (typeof session.required_question_count === 'number') {
            setRequiredCount(session.required_question_count);
          }
        }
        setQuotaReached(reached);
        setStatus('ready');
        setRestoreError(null);
        setStickEpoch((epochCount) => epochCount + 1);
        if (
          session &&
          !reached &&
          !merged.currentQuestion &&
          goal.status === 'diagnosing'
        ) {
          void requestNextQuestionRef.current(urlGoalId);
        }
      } catch (err) {
        if (cancelled || epoch !== interactionRef.current) {
          return;
        }
        setRestoreError(apiErrorMessage(err) || t('loadError'));
        setChatStarted(true);
        setGoalId(urlGoalId);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [apiErrorMessage, authenticated, restoreEpoch, router, t, urlGoalId]);

  const handleSubmit = useCallback(() => {
    const text = value.trim();
    if (!text || status !== 'ready' || quotaReached || confirmPending) {
      return;
    }
    if (!authenticated) {
      return;
    }

    interactionRef.current += 1;
    const epochAtSubmit = interactionRef.current;
    setDismissedGoalId(null);
    setChatStarted(true);
    setValue('');
    setStatus('submitted');
    setConfirmError(null);
    setStickEpoch((epoch) => epoch + 1);
    setMessages((prev) => [
      ...prev,
      { id: newMessageId('u'), role: 'user', text },
    ]);
    setPendingAssistant();

    if (!goalId) {
      createMutation.mutate(
        { raw_text: text },
        {
          onSuccess: (goal) => {
            if (epochAtSubmit !== interactionRef.current) {
              return;
            }
            setGoalId(goal.id);
            setAnsweredCount(1);
            appendAssistant(t('dashboard.createdAck', { text: goal.raw_text }));
            router.push(goalSearchHref(pathname, goal.id));
            void requestNextQuestion(goal.id);
          },
          onError: (err) => {
            if (epochAtSubmit !== interactionRef.current) {
              return;
            }
            appendAssistant(apiErrorMessage(err) || t('loadError'));
            setStatus('error');
            window.setTimeout(() => {
              if (epochAtSubmit === interactionRef.current) {
                setStatus('ready');
              }
            }, 400);
          },
        }
      );
      return;
    }

    const question = currentQuestionRef.current;
    if (!question) {
      clearPendingAssistant();
      appendAssistant(t('followupWaiting'));
      setStatus('ready');
      return;
    }

    setStatus('streaming');
    void submitDiagnosticAnswer(goalId, {
      question_id: question.question_id,
      answer: { kind: 'short_text', text },
    })
      .then(async (res) => {
        if (epochAtSubmit !== interactionRef.current) {
          return;
        }
        clearPendingAssistant();
        const next = res.current_question ?? res.next_question ?? null;
        const reached = applyQuotaState({
          answered_count: res.answered_count,
          required_question_count: res.required_question_count,
          session_status: res.session_status,
          current_question: next,
        });

        if (res.goal_status !== 'diagnosing') {
          appendAssistant(
            t('dashboard.clarifyAck', {
              status: t.has(`status.${res.goal_status}`)
                ? t(`status.${res.goal_status}` as 'status.draft')
                : res.goal_status,
            })
          );
          setQuotaReached(true);
          setCurrentQuestion(null);
          setStatus('ready');
          setStickEpoch((epoch) => epoch + 1);
          return;
        }

        if (reached) {
          setCurrentQuestion(null);
          appendAssistant(t('dashboard.quotaReachedHint'));
          setStatus('ready');
          setStickEpoch((epoch) => epoch + 1);
          return;
        }

        if (followupQuestionText(next) && next) {
          setCurrentQuestion(next);
          appendAssistant(next.question);
          setStatus('ready');
          setStickEpoch((epoch) => epoch + 1);
          return;
        }

        setCurrentQuestion(null);
        await requestNextQuestion(goalId);
      })
      .catch((err) => {
        if (epochAtSubmit !== interactionRef.current) {
          return;
        }
        appendAssistant(apiErrorMessage(err) || t('loadError'));
        setStatus('error');
        window.setTimeout(() => {
          if (epochAtSubmit === interactionRef.current) {
            setStatus('ready');
          }
        }, 400);
      });
  }, [
    apiErrorMessage,
    appendAssistant,
    applyQuotaState,
    authenticated,
    clearPendingAssistant,
    confirmPending,
    createMutation,
    goalId,
    pathname,
    quotaReached,
    requestNextQuestion,
    router,
    setPendingAssistant,
    status,
    t,
    value,
  ]);

  const handleConfirmCreate = useCallback(() => {
    if (!goalId || confirmPending) {
      return;
    }
    setConfirmPending(true);
    setConfirmError(null);
    setStatus('submitted');
    void finishDiagnostic(goalId)
      .then(async (res) => {
        queryClient.removeQueries({ queryKey: queryKeys.diagnostic(goalId) });
        queryClient.setQueryData(queryKeys.goal(goalId), (prev) => {
          if (!prev || typeof prev !== 'object') {
            return prev;
          }
          return { ...prev, status: res.goal_status };
        });
        await queryClient.invalidateQueries({ queryKey: queryKeys.goals });
        appendAssistant(
          t('dashboard.confirmCreateAck', {
            status: t.has(`status.${res.goal_status}`)
              ? t(`status.${res.goal_status}` as 'status.draft')
              : res.goal_status,
          })
        );
        setStickEpoch((epoch) => epoch + 1);
        setStatus('ready');
        router.push(`/goals/${goalId}`);
      })
      .catch((err) => {
        setConfirmError(apiErrorMessage(err) || t('loadError'));
        setConfirmPending(false);
        setStatus('error');
        window.setTimeout(() => setStatus('ready'), 400);
      });
  }, [
    apiErrorMessage,
    appendAssistant,
    confirmPending,
    goalId,
    queryClient,
    router,
    t,
  ]);

  const composerDisabled = quotaReached || confirmPending;

  const composer = (
    <PromptInput
      className="w-full"
      status={composerDisabled ? 'submitted' : status}
      value={value}
      isDisabled={composerDisabled}
      onSubmit={handleSubmit}
      onValueChange={setValue}
      onStop={() => setStatus('ready')}
    >
      <PromptInput.Shell className="shadow-overlay">
        <PromptInput.Content>
          <PromptInput.TextArea
            className="min-h-19"
            placeholder={
              quotaReached
                ? t('dashboard.quotaComposerPlaceholder')
                : t('createPlaceholder')
            }
          />
        </PromptInput.Content>
        <PromptInput.Toolbar>
          <PromptInput.ToolbarStart>
            <PromptInput.Action
              aria-label={t('dashboard.voiceAria')}
              tooltip={t('dashboard.voiceAria')}
              isDisabled
            >
              <Microphone className="size-4" />
            </PromptInput.Action>
            <PromptInput.Action
              aria-label={t('dashboard.attachAria')}
              tooltip={t('dashboard.attachAria')}
              isDisabled
            >
              <CirclePlus className="size-4" />
            </PromptInput.Action>
          </PromptInput.ToolbarStart>
          <PromptInput.ToolbarEnd>
            <PromptInput.Send aria-label={t('chatSend')}>
              <ArrowUp className="size-4" />
            </PromptInput.Send>
          </PromptInput.ToolbarEnd>
        </PromptInput.Toolbar>
      </PromptInput.Shell>
    </PromptInput>
  );

  if (meQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-muted">{t('loading')}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(meQuery.error) || t('loadError')}
        </p>
        <Button
          className="mt-4"
          variant="secondary"
          onPress={() => {
            void meQuery.refetch();
          }}
        >
          {t('retry')}
        </Button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="py-12">
        <h1 className="text-4xl">{tGate('goalsTitle')}</h1>
        <p className="mt-4 max-w-lg text-muted">{tGate('goalsBody')}</p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
      </section>
    );
  }

  return (
    <LazyMotion features={domAnimation}>
      <m.div
        layout
        className={
          inConversation
            ? 'flex min-h-0 flex-1 flex-col overflow-hidden'
            : 'mx-auto flex min-h-[520px] w-full max-w-[920px] flex-1 flex-col items-center justify-center gap-6 px-4'
        }
        transition={layoutTransition}
      >
        {inConversation ? (
          <div className="flex shrink-0 items-center px-4 pt-3">
            <Button size="sm" variant="ghost" onPress={handleBack}>
              <ChevronLeft aria-hidden className="size-4" />
              {t('dashboard.back')}
            </Button>
          </div>
        ) : null}

        <AnimatePresence initial={false} mode="popLayout">
          {!inConversation ? (
            <m.div
              key="empty-hero"
              className="flex w-full flex-col items-center gap-2 text-center"
              initial={false}
              exit={
                reduceMotion
                  ? { opacity: 0 }
                  : { opacity: 0, y: -16, filter: 'blur(4px)' }
              }
              transition={transition}
            >
              <h2 className="text-3xl font-normal tracking-tight text-foreground">
                {t('dashboard.heroBefore')}{' '}
                <TextShimmer className="text-muted">
                  {t('dashboard.heroAccent')}
                </TextShimmer>
              </h2>
              <p className="text-sm text-muted">{t('chatLead')}</p>
            </m.div>
          ) : null}
        </AnimatePresence>

        {inConversation ? (
          <ChatConversation
            className="min-h-0 flex-1"
            initial="instant"
            resize="smooth"
            stickToBottomKey={stickEpoch}
          >
            <ChatConversation.Content className="flex min-h-0 flex-col">
              <div className="flex w-full flex-col gap-8 pt-6 pb-6">
                {messages.length === 0 && !restoreError ? (
                  <p className="text-muted" role="status">
                    {t('diagnosticLoading')}
                  </p>
                ) : null}
                {messages.length === 0 && restoreError ? (
                  <div className="flex flex-col items-start gap-3" role="alert">
                    <p className="text-red-800">{restoreError}</p>
                    <Button
                      size="sm"
                      variant="secondary"
                      onPress={() => {
                        setMessages([]);
                        setRestoreError(null);
                        setRestoreEpoch((epoch) => epoch + 1);
                      }}
                    >
                      {t('retry')}
                    </Button>
                  </div>
                ) : null}
                <AnimatePresence initial={false}>
                  {messages.map((message) => (
                    <m.div
                      key={message.id}
                      initial={
                        reduceMotion ? { opacity: 0 } : { opacity: 0, y: 12 }
                      }
                      animate={{ opacity: 1, y: 0 }}
                      transition={transition}
                    >
                      {message.role === 'user' ? (
                        <ChatMessage.User>
                          <ChatMessage.Bubble>
                            <ChatMessage.Content>
                              {message.text}
                            </ChatMessage.Content>
                          </ChatMessage.Bubble>
                        </ChatMessage.User>
                      ) : (
                        <ChatMessage.Assistant>
                          <ChatMessage.Avatar
                            alt={t('dashboard.assistantAlt')}
                          />
                          <ChatMessage.Body>
                            {message.pending && !message.text ? (
                              <ChatLoader.Dots label={t('creating')} />
                            ) : message.streaming ? (
                              <ChatMessage.Content>
                                <StreamMarkdown
                                  isStreaming
                                  animated={!reduceMotion}
                                  caret={reduceMotion ? undefined : 'block'}
                                >
                                  {message.text}
                                </StreamMarkdown>
                              </ChatMessage.Content>
                            ) : (
                              <ChatMessage.Content>
                                <Markdown>{message.text}</Markdown>
                              </ChatMessage.Content>
                            )}
                          </ChatMessage.Body>
                        </ChatMessage.Assistant>
                      )}
                    </m.div>
                  ))}
                </AnimatePresence>
              </div>
              <ChatConversation.ScrollAnchor />
            </ChatConversation.Content>
            <ChatConversation.ScrollButton
              aria-label={t('dashboard.scrollToBottom')}
            />
          </ChatConversation>
        ) : null}

        <m.div
          layout="position"
          className={
            inConversation ? 'w-full shrink-0 p-4' : 'w-full max-w-[780px]'
          }
          transition={layoutTransition}
        >
          <div className="flex w-full flex-col gap-3">
            {quotaReached && goalId ? (
              <div className="flex flex-col gap-2">
                {requiredCount != null ? (
                  <p className="text-sm text-muted">
                    {t('diagnosticProgress', {
                      answered: answeredCount,
                      required: requiredCount,
                    })}
                  </p>
                ) : null}
                <Button
                  fullWidth
                  isDisabled={confirmPending}
                  isPending={confirmPending}
                  onPress={handleConfirmCreate}
                >
                  {confirmPending
                    ? t('dashboard.confirmCreating')
                    : t('dashboard.confirmCreate')}
                </Button>
                {confirmError ? (
                  <p className="text-sm text-red-800" role="alert">
                    {confirmError}
                  </p>
                ) : null}
              </div>
            ) : null}
            {restoreError && messages.length > 0 ? (
              <div className="flex flex-col items-start gap-2" role="alert">
                <p className="text-sm text-red-800">{restoreError}</p>
                <Button
                  size="sm"
                  variant="secondary"
                  onPress={() => {
                    forceResumeRef.current = true;
                    setRestoreError(null);
                    setRestoreEpoch((epoch) => epoch + 1);
                  }}
                >
                  {t('retry')}
                </Button>
              </div>
            ) : null}
            {!quotaReached &&
            !(inConversation && messages.length === 0 && !currentQuestion) ? (
              <div className="w-full">{composer}</div>
            ) : null}
          </div>
        </m.div>

        <AnimatePresence initial={false} mode="popLayout">
          {!inConversation ? (
            <m.div
              key="empty-suggestions"
              className="w-full max-w-[560px]"
              initial={false}
              exit={
                reduceMotion
                  ? { opacity: 0 }
                  : { opacity: 0, y: 12, scale: 0.98 }
              }
              transition={transition}
            >
              <PromptSuggestion className="w-full">
                <PromptSuggestion.Items className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {suggestions.map((label, index) => {
                    const Icon =
                      SUGGESTION_ICONS[index % SUGGESTION_ICONS.length]!;
                    return (
                      <PromptSuggestion.Item
                        key={label}
                        className="items-center justify-start"
                        showEndIcon={false}
                        onPress={() => setValue(label)}
                      >
                        <span className="inline-flex min-w-0 items-center gap-2">
                          <Icon className="size-4 shrink-0" />
                          <span className="truncate">{label}</span>
                        </span>
                      </PromptSuggestion.Item>
                    );
                  })}
                </PromptSuggestion.Items>
              </PromptSuggestion>
            </m.div>
          ) : null}
        </AnimatePresence>
      </m.div>
    </LazyMotion>
  );
}
