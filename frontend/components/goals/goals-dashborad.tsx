'use client';

import { useCallback, useId, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import {
  AnimatePresence,
  domAnimation,
  LazyMotion,
  m,
  useReducedMotion,
} from 'motion/react';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { usePathname, useRouter } from '@/i18n/navigation';
import {
  finishDiagnostic,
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
import { ChatConversation } from '@/ui/chat-conversation';
import { ChatLoader } from '@/ui/chat-loader';
import { ChatMessage } from '@/ui/chat-message';
import { Markdown, StreamMarkdown } from '@/ui/markdown';
import type { ChatStatus } from '@/ui/prompt-input';
import { PromptInput } from '@/ui/prompt-input';
import { PromptSuggestion } from '@/ui/prompt-suggestion';
import { TextShimmer } from '@/ui/text-shimmer';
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

  const currentQuestionRef = useRef<DiagnosticQuestion | null>(null);
  currentQuestionRef.current = currentQuestion;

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
      const streamId = beginStreamingAssistant();
      setStatus('streaming');
      try {
        const session = await postDiagnosticFollowup(id, {
          onVisible: (fields) => {
            patchStreamingAssistant(
              streamId,
              fields.question || fields.text || ''
            );
          },
        });
        const question = session.current_question;
        const text = followupQuestionText(question);
        const reached = applyQuotaState({
          answered_count: session.answered_count,
          required_question_count: session.required_question_count,
          session_status: session.session_status,
          current_question: question,
        });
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
        finishStreamingAssistant(streamId, null);
        appendAssistant(apiErrorMessage(err) || t('followupMissing'));
        setStatus('error');
        window.setTimeout(() => setStatus('ready'), 400);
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

  const handleSubmit = useCallback(() => {
    const text = value.trim();
    if (!text || status !== 'ready' || quotaReached || confirmPending) {
      return;
    }
    if (!authenticated) {
      return;
    }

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
            setGoalId(goal.id);
            setAnsweredCount(1);
            appendAssistant(t('dashboard.createdAck', { text: goal.raw_text }));
            void requestNextQuestion(goal.id);
          },
          onError: (err) => {
            appendAssistant(apiErrorMessage(err) || t('loadError'));
            setStatus('error');
            window.setTimeout(() => setStatus('ready'), 400);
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
        appendAssistant(apiErrorMessage(err) || t('loadError'));
        setStatus('error');
        window.setTimeout(() => setStatus('ready'), 400);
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
    quotaReached,
    requestNextQuestion,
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
        <h1 className="text-4xl">{tGate('goalsTitle')}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {tGate('goalsBody')}
        </p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
      </section>
    );
  }

  return (
    <LazyMotion features={domAnimation}>
      <m.div
        layout
        className={
          chatStarted
            ? 'flex min-h-0 flex-1 flex-col overflow-hidden'
            : 'mx-auto flex min-h-[520px] w-full max-w-[920px] flex-1 flex-col items-center justify-center gap-6 px-4'
        }
        transition={layoutTransition}
      >
        <AnimatePresence initial={false} mode="popLayout">
          {!chatStarted ? (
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

        {chatStarted ? (
          <ChatConversation
            className="min-h-0 flex-1"
            initial="instant"
            resize="smooth"
            stickToBottomKey={stickEpoch}
          >
            <ChatConversation.Content className="flex min-h-0 flex-col">
              <div className="flex w-full flex-col gap-8 pt-6 pb-6">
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
            chatStarted ? 'w-full shrink-0 p-4' : 'w-full max-w-[780px]'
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
            {!quotaReached ? <div className="w-full">{composer}</div> : null}
          </div>
        </m.div>

        <AnimatePresence initial={false} mode="popLayout">
          {!chatStarted ? (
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
