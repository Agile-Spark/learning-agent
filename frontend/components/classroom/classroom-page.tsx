'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { ClassroomComposer } from '@/components/classroom/composer';
import { MessageList } from '@/components/classroom/message-list';
import { StopHelpDialog } from '@/components/classroom/stop-help-dialog';
import { TeacherPanel } from '@/components/classroom/teacher-panel';
import { useClassroomSse } from '@/hooks/use-classroom-sse';
import { Link, usePathname } from '@/i18n/navigation';
import {
  cancelClassroomV2Run,
  getClassroomV2Snapshot,
} from '@/lib/api/classroom-v2';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  markLeaveTipSeen,
  shouldShowLeaveTip,
} from '@/lib/classroom/leave-tip';
import {
  applySessionEvent,
  applySnapshot,
  type ClassroomSessionState,
  createInitialSessionState,
  deriveComposerCapabilities,
  hasActiveSlot,
  lockFromAcceptedRun,
  type OutcomeClass,
  releaseSlotFromAuthority,
} from '@/lib/classroom/session-store';
import {
  noticesToMessages,
  snapshotToSessionInput,
} from '@/lib/classroom/v2-map';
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

type HelpFlow =
  | { kind: 'idle' }
  | { kind: 'guide' }
  | { kind: 'awaiting_cancel' }
  | { kind: 'race' };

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
  const [session, setSession] = useState<ClassroomSessionState>(() =>
    createInitialSessionState()
  );
  const [helpFlow, setHelpFlow] = useState<HelpFlow>({ kind: 'idle' });
  const [stopping, setStopping] = useState(false);
  const [leaveTip, setLeaveTip] = useState<string | null>(null);
  /** SSE after_seq seed — set from snapshot only (not every event). */
  const [sseAfterSeq, setSseAfterSeq] = useState<number | null>(null);
  const listEndRef = useRef<HTMLDivElement>(null);
  /** In-flight turn abort — only for explicit Stop, never on unmount (IMP-5d). */
  const turnAbortRef = useRef<AbortController | null>(null);
  const helpFlowRef = useRef(helpFlow);
  helpFlowRef.current = helpFlow;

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
    return events?.at(-1)?.event_id ?? session.lastEventId;
  }, [historyQuery.data, session.lastEventId]);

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

  // Hydration → Session Store (single authority via v2 snapshot when ready).
  useEffect(() => {
    if (!threadId) {
      setSseAfterSeq(null);
      return;
    }
    if (restoring) {
      setSession((prev) =>
        applySnapshot(prev, {
          threadId,
          hydration: 'restoring',
          activeRunId: null,
          runStatus: 'idle',
        })
      );
      return;
    }
    if (restoreFailed) {
      setSession((prev) =>
        applySnapshot(prev, {
          threadId,
          hydration: 'restore_failed',
        })
      );
      return;
    }
    if (hydrated) {
      setSession((prev) =>
        applySnapshot(prev, {
          threadId,
          hydration: 'ready',
          lastEventId: historyQuery.data?.events.at(-1)?.event_id ?? null,
        })
      );
      // 织梦重进：GET snapshot → Store 以 active_run／can_send 为权威
      void getClassroomV2Snapshot(threadId)
        .then((snap) => {
          setSession((prev) =>
            applySnapshot(prev, snapshotToSessionInput(snap))
          );
          setSseAfterSeq(snap.last_seq);
          const noticeMsgs = noticesToMessages(snap.notices, (kind) => {
            if (kind === 't05_a') {
              return t('noticeT05ABody');
            }
            if (kind === 't05_b') {
              return t('noticeT05BBody');
            }
            if (kind === 'limited_help') {
              return t('noticeLimitedHelpBody');
            }
            return t('noticeGeneric');
          });
          if (noticeMsgs.length > 0) {
            setSessionMessages((prev) => {
              let next = prev;
              for (const msg of noticeMsgs) {
                next = upsertMessage(next, msg);
              }
              return next;
            });
          }
        })
        .catch(() => {
          // Soft-fail: keep v1 hydration; do not invent unlock (M8).
          setSseAfterSeq(0);
        });
    }
  }, [
    threadId,
    restoring,
    restoreFailed,
    hydrated,
    historyQuery.data?.events,
    setSessionMessages,
    t,
  ]);

  useEffect(() => {
    listEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [hydrated, messages.length]);

  // IMP-5d: leave / SSE disconnect ≠ cancel. One-shot tip while active (non-blocking).
  useEffect(() => {
    if (!hasActiveSlot(session) || !shouldShowLeaveTip()) {
      return;
    }
    markLeaveTipSeen();
    setLeaveTip(t('leaveWontStop'));
  }, [session, t]);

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

  const pushNotice = useCallback(
    (
      id: string,
      text: string,
      noticeKind: ClassroomChatMessage['noticeKind']
    ) => {
      setSessionMessages((prev) =>
        upsertMessage(prev, {
          id,
          role: 'notice',
          text,
          noticeKind,
        })
      );
    },
    [setSessionMessages]
  );

  const requestHelp = useCallback(() => {
    if (!threadId) {
      return;
    }
    helpMutation.mutate(undefined, {
      onSuccess: () => {
        setSessionMessages((prev) =>
          upsertMessage(prev, {
            id: `help_${Date.now()}`,
            role: 'system',
            text: t('helpSystemNote'),
          })
        );
        void threadQuery.refetch();
        setHelpFlow({ kind: 'idle' });
      },
      onError: (err) => {
        showToast(apiErrorMessage(err));
        setHelpFlow({ kind: 'idle' });
      },
    });
  }, [
    apiErrorMessage,
    helpMutation,
    setSessionMessages,
    showToast,
    t,
    threadId,
    threadQuery,
  ]);

  const onTerminalRelease = useCallback(
    (outcome?: OutcomeClass) => {
      setSession((prev) => releaseSlotFromAuthority(prev, outcome));
      setStopping(false);
      const flow = helpFlowRef.current;
      if (flow.kind === 'awaiting_cancel') {
        if (outcome === 'success' || outcome === 't05_b_degraded') {
          setHelpFlow({ kind: 'race' });
        } else {
          requestHelp();
        }
      }
    },
    [requestHelp]
  );

  const onSseEvent = useCallback(
    (event: ClassroomSseEnvelope) => {
      setSession((prev) => {
        const withLive: ClassroomSessionState = {
          ...prev,
          sseConnection: 'live',
        };
        return applySessionEvent(withLive, {
          type: event.type,
          event_id: event.event_id,
          seq: event.seq,
          data: {
            ...event.data,
            run_id: event.run_id ?? event.data.run_id,
          },
        });
      });

      if (event.type === 'snapshot_hint') {
        void threadQuery.refetch();
        if (threadId) {
          void getClassroomV2Snapshot(threadId)
            .then((snap) => {
              setSession((prev) =>
                applySnapshot(prev, snapshotToSessionInput(snap))
              );
            })
            .catch(() => undefined);
        }
        return;
      }

      if (
        event.type === 'run.cancelled' ||
        event.type === 'run.completed' ||
        event.type === 'run.failed'
      ) {
        const outcome =
          event.type === 'run.failed'
            ? ('t05_a_failed' as const)
            : event.type === 'run.completed'
              ? ((typeof event.data.outcome_class === 'string'
                  ? event.data.outcome_class
                  : 'success') as OutcomeClass)
              : undefined;
        if (event.type === 'run.cancelled') {
          onTerminalRelease(undefined);
        } else {
          onTerminalRelease(outcome ?? null);
        }
        if (
          event.type === 'run.completed' &&
          (event.data.outcome_class === 't05_b_degraded' ||
            event.data.outcome_class === 'degraded')
        ) {
          pushNotice(`notice_${event.event_id}`, t('noticeT05BBody'), 't05_b');
        }
        if (
          event.type === 'run.failed' &&
          (event.data.outcome_class === 't05_a_failed' ||
            event.data.outcome_class === 'authority_unavailable')
        ) {
          pushNotice(`notice_${event.event_id}`, t('noticeT05ABody'), 't05_a');
        }
        if (event.data.outcome_class === 'limited_help') {
          pushNotice(
            `notice_${event.event_id}`,
            t('noticeLimitedHelpBody'),
            'limited_help'
          );
        }
        if (
          typeof event.data.notice_code === 'string' &&
          event.data.notice_code
        ) {
          const code = event.data.notice_code;
          pushNotice(
            `notice_${event.event_id}`,
            typeof event.data.text === 'string' && event.data.text
              ? event.data.text
              : code.includes('limited')
                ? t('noticeLimitedHelpBody')
                : code.includes('t05_b') || code.includes('optional')
                  ? t('noticeT05BBody')
                  : code.includes('t05_a') || code.includes('authority')
                    ? t('noticeT05ABody')
                    : t('noticeGeneric'),
            code.includes('limited')
              ? 'limited_help'
              : code.includes('t05_b') || code.includes('optional')
                ? 't05_b'
                : code.includes('t05_a') || code.includes('authority')
                  ? 't05_a'
                  : 'generic'
          );
        }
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
      if (event.type === 'notice' || event.data.part_kind === 'notice') {
        const text = readTextPayload(event.data);
        if (text) {
          const kindRaw =
            typeof event.data.notice_kind === 'string'
              ? event.data.notice_kind
              : typeof event.data.outcome_class === 'string'
                ? event.data.outcome_class
                : 'generic';
          pushNotice(
            event.event_id,
            text,
            kindRaw.includes('t05_a') || kindRaw.includes('authority')
              ? 't05_a'
              : kindRaw.includes('t05_b') || kindRaw.includes('degrad')
                ? 't05_b'
                : kindRaw.includes('limited')
                  ? 'limited_help'
                  : 'generic'
          );
        }
        return;
      }
      if (event.type === 'phase_changed' || event.type === 'help_requested') {
        void threadQuery.refetch();
      }
    },
    [
      onTerminalRelease,
      pushNotice,
      setSessionMessages,
      t,
      threadId,
      threadQuery,
    ]
  );

  const onSseError = useCallback(() => {
    // Reconnecting ≠ cancel; run authority unchanged.
    setSession((prev) => ({ ...prev, sseConnection: 'reconnecting' }));
  }, []);

  useClassroomSse({
    threadId,
    enabled: sseEnabled && sseAfterSeq != null,
    // IMP-5d：after_seq = last_seq 续看；断开≠取消
    afterSeq: sseAfterSeq,
    preferV2: true,
    initialLastEventId: lastEventId,
    onEvent: onSseEvent,
    onConnectionError: onSseError,
  });

  const capabilities = useMemo(() => {
    const caps = deriveComposerCapabilities(session);
    // Local stream lock: pending turn locks send (never unlocks alone).
    if (turnMutation.isPending && caps.canSend) {
      return {
        ...caps,
        canSend: false,
        canHelp: false,
        helpGuidesStop: true,
        canStop: true,
        stopLabel: 'stop' as const,
        sendDisabledReason: 'active' as const,
        statusPillKey: caps.statusPillKey ?? ('running' as const),
      };
    }
    return caps;
  }, [session, turnMutation.isPending]);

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
      // M8: never send while active slot / pending turn.
      if (hasActiveSlot(session) || turnMutation.isPending) {
        return;
      }
      const caps = deriveComposerCapabilities(session);
      if (!caps.canSend) {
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
      // Lock from accept authority — local pending id until server run id exists.
      setSession((prev) =>
        lockFromAcceptedRun(prev, `local_pending_${Date.now()}`, 'running')
      );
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
              // Explicit stop may race completion — handled by helpFlow race.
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
            if (res.context_meta?.degraded) {
              pushNotice(
                `notice_degraded_${res.turn_id}`,
                t('noticeT05BBody'),
                't05_b'
              );
              onTerminalRelease('t05_b_degraded');
            } else {
              onTerminalRelease('success');
            }
            void threadQuery.refetch();
          },
          onError: (err) => {
            if (controller.signal.aborted) {
              // Explicit stop → treat as cancelled terminal for help-after-stop.
              onTerminalRelease(undefined);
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
            onTerminalRelease(null);
          },
        }
      );
    },
    [
      apiErrorMessage,
      onTerminalRelease,
      pushNotice,
      session,
      setSessionMessages,
      showToast,
      t,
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

  const performCancel = useCallback(async () => {
    setStopping(true);
    const runId = session.activeRunId;
    // Explicit Stop only — never on leave / SSE drop (IMP-5d).
    if (runId && !runId.startsWith('local_pending_')) {
      try {
        const result = await cancelClassroomV2Run(runId);
        if (result.status === 'cancelled') {
          // queued 直达 cancelled：占用已释放
          onTerminalRelease(undefined);
          return;
        }
        // cancel_requested ≠ 已停：保持锁定，等 journal／SSE 终态
        setSession((prev) =>
          applySessionEvent(prev, {
            type: 'run.cancellation.requested',
            data: { run_id: result.run_id },
          })
        );
        return;
      } catch (err) {
        showToast(apiErrorMessage(err));
        setStopping(false);
        return;
      }
    }
    // v1 本地 pending turn：仅显式 Stop 时中止流（非关页路径）
    setSession((prev) =>
      applySessionEvent(prev, {
        type: 'run.cancellation.requested',
        data: { run_id: prev.activeRunId },
      })
    );
    turnAbortRef.current?.abort();
  }, [apiErrorMessage, onTerminalRelease, session.activeRunId, showToast]);

  const onStop = () => {
    void performCancel();
  };

  const onHelp = () => {
    if (!threadId) {
      return;
    }
    if (capabilities.helpGuidesStop || hasActiveSlot(session)) {
      setHelpFlow({ kind: 'guide' });
      return;
    }
    if (!capabilities.canHelp) {
      return;
    }
    requestHelp();
  };

  const onStopAndHelpConfirm = () => {
    setHelpFlow({ kind: 'awaiting_cancel' });
    void performCancel().then(() => {
      // If abort ends the v1 stream quickly, onTerminalRelease will auto-help.
    });
  };

  const onRaceConfirm = () => {
    requestHelp();
  };

  const onHelpDialogCancel = () => {
    setHelpFlow({ kind: 'idle' });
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

  return (
    <section className="mx-auto max-w-7xl py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href={`/goals/${goalId}`} className="la-link">
          ← {tGoals('backToGoal')}
        </Link>
        <p className="text-sm text-[var(--slate)]" role="status">
          {restoring
            ? t('restoring')
            : session.sseConnection === 'live'
              ? t('sseLive')
              : session.sseConnection === 'reconnecting'
                ? t('sseReconnecting')
                : t('sseConnecting')}
        </p>
      </div>

      <h1 className="mt-6 max-w-3xl text-3xl leading-tight md:text-4xl">
        {t('title')}
      </h1>
      <p className="mt-2 text-[var(--muted)]">{goalTitle}</p>
      {leaveTip ? (
        <p className="mt-2 text-sm text-[var(--muted)]" role="status">
          {leaveTip}
        </p>
      ) : null}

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
            capabilities={capabilities}
            submitting={turnMutation.isPending}
            helping={helpMutation.isPending}
            stopping={stopping}
            onSubmit={onSubmitTurn}
            onHelp={onHelp}
            onStop={onStop}
          />
        </div>
      </div>

      <StopHelpDialog
        open={helpFlow.kind === 'guide' || helpFlow.kind === 'race'}
        mode={helpFlow.kind === 'race' ? 'race_finished' : 'stop_then_help'}
        busy={stopping || helpMutation.isPending}
        onConfirm={
          helpFlow.kind === 'race' ? onRaceConfirm : onStopAndHelpConfirm
        }
        onCancel={onHelpDialogCancel}
      />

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
