'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { ClassroomComposer } from '@/components/classroom/composer';
import { MessageList } from '@/components/classroom/message-list';
import { TeacherPanel } from '@/components/classroom/teacher-panel';
import { useClassroomSse } from '@/hooks/use-classroom-sse';
import { Link, usePathname } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useClassroomBootstrapQuery,
  useClassroomHelpMutation,
  useClassroomHistoryQuery,
  useClassroomThreadQuery,
  useClassroomTurnMutation,
  useGoalQuery,
  useMeQuery,
  usePlanQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import {
  type ClassroomChatMessage,
  type ClassroomPhase,
  type ClassroomSseEnvelope,
  type ClassroomThreadResponse,
  historyEventsToMessages,
} from '@/lib/schemas/classroom';
import {
  canEnterClassroom,
  lessonScriptForNode,
  syllabusFromUnknown,
} from '@/lib/schemas/goals';

function readTextPayload(data: Record<string, unknown>): string | null {
  const text = data.text;
  return typeof text === 'string' && text.trim() ? text : null;
}

function upsertMessage(
  prev: ClassroomChatMessage[],
  next: ClassroomChatMessage
): ClassroomChatMessage[] {
  if (prev.some((m) => m.id === next.id)) {
    return prev;
  }
  if (next.role === 'user' || next.role === 'assistant') {
    const localIdx = prev.findIndex(
      (m) =>
        m.id.startsWith('local_') &&
        m.role === next.role &&
        m.text === next.text
    );
    if (localIdx >= 0) {
      const copy = [...prev];
      copy[localIdx] = next;
      return copy;
    }
  }
  if (
    next.role === 'assistant' &&
    prev.some((m) => m.role === 'assistant' && m.text === next.text)
  ) {
    return prev;
  }
  return [...prev, next];
}

type Props = {
  goalId: string;
};

export function ClassroomPage({ goalId }: Props) {
  const t = useTranslations('classroom');
  const tGoals = useTranslations('goals');
  const tGate = useTranslations('gate');
  const apiErrorMessage = useApiErrorMessage();
  const pathname = usePathname();
  const [toast, setToast] = useState<string | null>(null);
  /** Live / optimistic overlays keyed by thread (avoids reset-in-effect). */
  const [sessionBag, setSessionBag] = useState<{
    threadId: string | null;
    messages: ClassroomChatMessage[];
  }>({ threadId: null, messages: [] });
  const [latestDebugContext, setLatestDebugContext] = useState<Record<
    string,
    unknown
  > | null>(null);
  const [draftReply, setDraftReply] = useState<string | null>(null);
  const [sseStatus, setSseStatus] = useState<'idle' | 'live' | 'reconnecting'>(
    'idle'
  );
  const listEndRef = useRef<HTMLDivElement>(null);
  const turnAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      turnAbortRef.current?.abort();
    };
  }, []);

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const goalQuery = useGoalQuery(goalId, authenticated);

  const goal = goalQuery.data;
  const mayEnter = Boolean(goal && canEnterClassroom(goal.status));
  const planQuery = usePlanQuery(goalId, mayEnter);

  const bootstrapQuery = useClassroomBootstrapQuery(goalId, mayEnter);
  const threadId = bootstrapQuery.data?.id ?? null;

  const threadQuery = useClassroomThreadQuery(threadId, Boolean(threadId));
  const historyQuery = useClassroomHistoryQuery(threadId, Boolean(threadId));
  const thread: ClassroomThreadResponse | undefined =
    threadQuery.data ?? bootstrapQuery.data;

  const turnMutation = useClassroomTurnMutation(threadId ?? '');
  const helpMutation = useClassroomHelpMutation(threadId ?? '');

  const sessionMessages = useMemo(
    () => (sessionBag.threadId === threadId ? sessionBag.messages : []),
    [sessionBag, threadId]
  );
  const setSessionMessages = useCallback(
    (
      updater:
        | ClassroomChatMessage[]
        | ((prev: ClassroomChatMessage[]) => ClassroomChatMessage[])
    ) => {
      setSessionBag((prev) => {
        const base = prev.threadId === threadId ? prev.messages : [];
        const next = typeof updater === 'function' ? updater(base) : updater;
        return { threadId, messages: next };
      });
    },
    [threadId]
  );

  const historyMessages = useMemo(() => {
    if (!historyQuery.data) {
      return [] as ClassroomChatMessage[];
    }
    return historyEventsToMessages(historyQuery.data.events);
  }, [historyQuery.data]);

  const lastEventId = useMemo(() => {
    const events = historyQuery.data?.events;
    return events?.at(-1)?.event_id ?? null;
  }, [historyQuery.data]);

  const messages = useMemo(() => {
    let merged = historyMessages;
    for (const msg of sessionMessages) {
      merged = upsertMessage(merged, msg);
    }
    return merged;
  }, [historyMessages, sessionMessages]);

  const hydrated = historyQuery.isSuccess;
  const restoreFailed = historyQuery.isError;
  const restoring =
    Boolean(threadId) && !hydrated && !restoreFailed && historyQuery.isFetching;
  const emptyHistory =
    hydrated &&
    historyMessages.length === 0 &&
    !bootstrapQuery.data?.opening_message;
  const sseEnabled = Boolean(threadId) && hydrated && !restoreFailed;

  useEffect(() => {
    if (!hydrated) {
      return;
    }
    listEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [hydrated, messages.length]);

  const openingMessage = useMemo((): ClassroomChatMessage | null => {
    const opening = bootstrapQuery.data?.opening_message;
    const id = bootstrapQuery.data?.id;
    if (!opening || !id) {
      return null;
    }
    return {
      id: `opening_${id}`,
      role: 'assistant',
      text: opening,
    };
  }, [bootstrapQuery.data?.id, bootstrapQuery.data?.opening_message]);

  const displayMessages = useMemo(() => {
    if (!openingMessage) {
      return messages;
    }
    if (
      messages.some(
        (m) => m.id === openingMessage.id || m.text === openingMessage.text
      )
    ) {
      return messages;
    }
    return [openingMessage, ...messages];
  }, [messages, openingMessage]);

  const onSseEvent = useCallback(
    (event: ClassroomSseEnvelope) => {
      setSseStatus('live');
      if (event.type === 'snapshot_hint') {
        void threadQuery.refetch();
        return;
      }
      if (event.type === 'assistant_message') {
        const text = readTextPayload(event.data);
        if (text) {
          setSessionMessages((prev) =>
            upsertMessage(prev, {
              id: event.event_id,
              role: 'assistant',
              text,
              occurredAt: event.occurred_at,
            })
          );
        }
        return;
      }
      if (event.type === 'user_message') {
        const text = readTextPayload(event.data);
        if (text) {
          setSessionMessages((prev) =>
            upsertMessage(prev, {
              id: event.event_id,
              role: 'user',
              text,
              occurredAt: event.occurred_at,
            })
          );
        }
        return;
      }
      if (event.type === 'phase_changed' || event.type === 'help_requested') {
        void threadQuery.refetch();
      }
    },
    [setSessionMessages, threadQuery]
  );

  const onSseError = useCallback(() => {
    setSseStatus('reconnecting');
  }, []);

  useClassroomSse({
    threadId,
    enabled: sseEnabled,
    initialLastEventId: lastEventId,
    onEvent: onSseEvent,
    onConnectionError: onSseError,
  });

  const phase: ClassroomPhase = thread?.phase ?? 'TEACHING';
  const learningProgress =
    thread?.learning_progress ?? goal?.learning_progress ?? null;

  const goalTitle = useMemo(
    () => goal?.raw_text?.trim() || t('title'),
    [goal?.raw_text, t]
  );

  const submitTurn = useCallback(
    (message: string, options?: { replaceErrorId?: string }) => {
      if (!threadId) {
        return;
      }
      const localId = `local_user_${Date.now()}`;
      setSessionMessages((prev) => {
        let next = prev;
        if (options?.replaceErrorId) {
          next = next.filter((m) => m.id !== options.replaceErrorId);
        }
        return upsertMessage(next, {
          id: localId,
          role: 'user',
          text: message,
        });
      });
      setDraftReply('');
      turnAbortRef.current?.abort();
      const controller = new AbortController();
      turnAbortRef.current = controller;
      turnMutation.mutate(
        {
          message,
          signal: controller.signal,
          onVisible: (fields) => {
            setDraftReply(fields.assistant_message || fields.text);
          },
        },
        {
          onSuccess: (res) => {
            if (controller.signal.aborted) {
              return;
            }
            setDraftReply(null);
            if (res.debug_context && process.env.NODE_ENV === 'development') {
              setLatestDebugContext(res.debug_context);
            } else {
              setLatestDebugContext(null);
            }
            setSessionMessages((prev) =>
              upsertMessage(prev, {
                id: `local_assistant_${res.turn_id}`,
                role: 'assistant',
                text: res.assistant_message,
                contextMeta: res.context_meta ?? null,
              })
            );
            void threadQuery.refetch();
          },
          onError: (err) => {
            if (controller.signal.aborted) {
              return;
            }
            setDraftReply(null);
            showToast(apiErrorMessage(err));
            setSessionMessages((prev) =>
              upsertMessage(prev, {
                id: `local_error_${Date.now()}`,
                role: 'assistant',
                text: '',
                turnError: true,
                retryText: message,
              })
            );
          },
        }
      );
    },
    [
      apiErrorMessage,
      setSessionMessages,
      showToast,
      threadId,
      threadQuery,
      turnMutation,
    ]
  );

  const onSubmitTurn = (message: string) => {
    submitTurn(message);
  };

  const onRetryTurn = (text: string) => {
    const errorBubble = messages.find(
      (m) => m.turnError && m.retryText === text
    );
    submitTurn(text, { replaceErrorId: errorBubble?.id });
  };

  const onHelp = () => {
    if (!threadId) {
      return;
    }
    helpMutation.mutate(undefined, {
      onSuccess: () => {
        showToast(t('helpDone'));
        setSessionMessages((prev) =>
          upsertMessage(prev, {
            id: `help_${Date.now()}`,
            role: 'system',
            text: t('helpSystemNote'),
          })
        );
        void threadQuery.refetch();
      },
      onError: (err) => {
        showToast(apiErrorMessage(err));
      },
    });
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
          className="la-btn-secondary mt-4"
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
        <Link href={`/goals/${goalId}`} className="la-link">
          ← {tGoals('backToGoal')}
        </Link>
        <h1 className="mt-6 text-4xl">{tGate('classroomTitle')}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {tGate('classroomBody')}
        </p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
      </section>
    );
  }

  if (goalQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  if (goalQuery.isError) {
    return (
      <section className="py-12" role="alert">
        <Link href="/goals" className="la-link">
          ← {tGoals('backToList')}
        </Link>
        <p className="mt-8 text-red-800">
          {apiErrorMessage(goalQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="la-btn-secondary mt-4"
          onClick={() => {
            void goalQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  if (!mayEnter) {
    return (
      <section className="py-12">
        <Link href={`/goals/${goalId}`} className="la-link">
          ← {tGoals('backToGoal')}
        </Link>
        <h1 className="mt-6 text-4xl">{t('gateTitle')}</h1>
        <p className="mt-4 max-w-xl text-[var(--muted)]">{t('gateBody')}</p>
        <Link href={`/goals/${goalId}`} className="la-btn mt-8">
          {t('gateCta')}
        </Link>
      </section>
    );
  }

  if (bootstrapQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <Link href={`/goals/${goalId}`} className="la-link">
          ← {tGoals('backToGoal')}
        </Link>
        <p className="mt-8 text-[var(--muted)]">{t('bootstrapping')}</p>
      </section>
    );
  }

  if (bootstrapQuery.isError || !thread) {
    return (
      <section className="py-12" role="alert">
        <Link href={`/goals/${goalId}`} className="la-link">
          ← {tGoals('backToGoal')}
        </Link>
        <p className="mt-8 text-red-800">
          {bootstrapQuery.error
            ? apiErrorMessage(bootstrapQuery.error)
            : t('loadError')}
        </p>
        <button
          type="button"
          className="la-btn-secondary mt-4"
          onClick={() => {
            void bootstrapQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  const composerDisabled =
    restoring ||
    restoreFailed ||
    turnMutation.isPending ||
    helpMutation.isPending;

  return (
    <section className="mx-auto max-w-7xl py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href={`/goals/${goalId}`} className="la-link">
          ← {tGoals('backToGoal')}
        </Link>
        <p className="text-sm text-[var(--slate)]" role="status">
          {restoring
            ? t('restoring')
            : sseStatus === 'live'
              ? t('sseLive')
              : sseStatus === 'reconnecting'
                ? t('sseReconnecting')
                : t('sseConnecting')}
        </p>
      </div>

      <h1 className="mt-6 max-w-3xl text-3xl leading-tight md:text-4xl">
        {t('title')}
      </h1>
      <p className="mt-2 text-[var(--muted)]">{goalTitle}</p>

      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,280px)_1fr]">
        <TeacherPanel
          phase={phase}
          intensity={thread.intensity}
          scriptLevel={thread.script_level}
          currentNodeId={thread.current_node_id}
          helpPendingRetest={thread.help_pending_retest}
          learningProgress={learningProgress}
          debugContext={latestDebugContext}
        />

        <div className="flex min-h-[420px] flex-col gap-4">
          {restoring ? (
            <div
              className="la-card-lg text-center text-[var(--slate)]"
              aria-busy="true"
              role="status"
            >
              {t('restoring')}
            </div>
          ) : null}

          {restoreFailed ? (
            <div className="la-card-lg" role="alert">
              <p>{t('restoreFailed')}</p>
              <button
                type="button"
                className="la-btn-secondary mt-4"
                onClick={() => {
                  void historyQuery.refetch();
                }}
              >
                {t('retry')}
              </button>
            </div>
          ) : null}

          {!restoring && !restoreFailed ? (
            <>
              <SavedLessonScript
                threadScript={thread.lesson_script}
                nodeId={thread.current_node_id}
                plan={
                  planQuery.data?.phase === 'active' && planQuery.data.plan
                    ? planQuery.data.plan
                    : syllabusFromUnknown(goal?.plan_json)
                }
              />
              <MessageList
                messages={displayMessages}
                turnPending={turnMutation.isPending}
                draftReply={draftReply}
                emptyLabel={emptyHistory ? t('messagesEmpty') : undefined}
                onRetryTurn={onRetryTurn}
              />
              <div ref={listEndRef} />
            </>
          ) : null}

          <ClassroomComposer
            disabled={composerDisabled}
            submitting={turnMutation.isPending}
            helping={helpMutation.isPending}
            onSubmit={onSubmitTurn}
            onHelp={onHelp}
          />
        </div>
      </div>

      {toast ? (
        <p className="mt-6 text-sm text-[var(--muted)]" role="status">
          {toast}
        </p>
      ) : null}
    </section>
  );
}

function SavedLessonScript({
  threadScript,
  nodeId,
  plan,
}: {
  threadScript?: string | null;
  nodeId?: string | null;
  plan: ReturnType<typeof syllabusFromUnknown>;
}) {
  const t = useTranslations('classroom');
  const fromPlan = lessonScriptForNode(plan, nodeId);
  const script = threadScript?.trim() || fromPlan?.lesson_script || '';

  return (
    <section className="la-card-lg" aria-labelledby="lesson-script-heading">
      <h2 id="lesson-script-heading" className="text-base font-medium">
        {t('lessonScriptTitle')}
      </h2>
      <p className="mt-2 text-sm text-[var(--muted)]">
        {t('lessonScriptHint')}
      </p>
      {fromPlan?.title ? (
        <p className="mt-3 font-medium">{fromPlan.title}</p>
      ) : null}
      {script ? (
        <p className="mt-2 text-sm leading-relaxed whitespace-pre-wrap">
          {script}
        </p>
      ) : (
        <p className="mt-3 text-sm text-[var(--muted)]">
          {t('lessonScriptEmpty')}
        </p>
      )}
    </section>
  );
}
