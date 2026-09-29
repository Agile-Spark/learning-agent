'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { ApprovalPanel } from '@/components/approval-panel';
import { AuthGateActions } from '@/components/auth-gate-actions';
import { LinkButton } from '@/components/link-button';
import { StopHelpDialog } from '@/components/stop-help-dialog';
import { useClassroomSse } from '@/hooks/use-classroom-sse';
import { usePathname } from '@/i18n/navigation';
import { ApiError } from '@/lib/api/errors';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  markLeaveTipSeen,
  shouldShowLeaveTip,
} from '@/lib/classroom/leave-tip';
import {
  applyDraftEvent,
  draftFromSnapshot,
  type ReplyDraft,
} from '@/lib/classroom/reply-draft';
import {
  applySessionEvent,
  applySnapshot,
  createInitialSessionState,
  deriveComposerCapabilities,
  hasActiveSlot,
  lockFromAcceptedRun,
} from '@/lib/classroom/session-store';
import {
  mapV2RunStatusToStore,
  messageViewsToMessages,
  noticesToMessages,
  snapshotToSessionInput,
} from '@/lib/classroom/v2-map';
import {
  useClassroomV2AcceptRun,
  useClassroomV2Approval,
  useClassroomV2ApprovalDecision,
  useClassroomV2CancelRun,
  useClassroomV2Messages,
  useClassroomV2Snapshot,
  useClassroomV2Thread,
} from '@/lib/query/classroom-v2';
import { useGoalQuery, useMeQuery, usePlanQuery } from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import type { ClassroomSseEnvelope } from '@/lib/schemas/classroom';
import {
  canEnterClassroom,
  lessonScriptForNode,
  syllabusFromUnknown,
} from '@/lib/schemas/goals';
import { ClassroomChat } from '@/views/classroom-page/ClassroomChat';
import { Alert, Button, Card, Spinner } from '@heroui/react';

type HelpFlow = 'idle' | 'guide' | 'awaiting_cancel' | 'race';

function newRunKey(): string {
  return (
    globalThis.crypto?.randomUUID?.() ??
    `run_${Date.now()}_${Math.random().toString(36).slice(2)}`
  );
}

function isRequestTimeout(error: unknown): boolean {
  return error instanceof Error && error.name === 'TimeoutError';
}

export function ClassroomPage({ goalId }: { goalId: string }) {
  const t = useTranslations('classroom');
  const tGoals = useTranslations('goals');
  const tGate = useTranslations('gate');
  const pathname = usePathname();
  const apiErrorMessage = useApiErrorMessage();
  const meQuery = useMeQuery();
  const goalQuery = useGoalQuery(goalId, meQuery.isSuccess);
  const goal = goalQuery.data;
  const mayEnter = Boolean(goal && canEnterClassroom(goal.status));
  const threadQuery = useClassroomV2Thread(
    goalId,
    goal?.course_version_id,
    mayEnter
  );
  const threadId = threadQuery.data?.thread_id ?? null;
  const snapshotQuery = useClassroomV2Snapshot(threadId);
  const messagesQuery = useClassroomV2Messages(threadId);
  const acceptRun = useClassroomV2AcceptRun(threadId);
  const cancelRun = useClassroomV2CancelRun(threadId);
  const approvalId =
    typeof snapshotQuery.data?.waiting?.approval_id === 'string'
      ? snapshotQuery.data.waiting.approval_id
      : null;
  const approval = useClassroomV2Approval(
    snapshotQuery.data?.active_run?.run_id ?? null,
    approvalId
  );
  const decideApproval = useClassroomV2ApprovalDecision(
    threadId,
    snapshotQuery.data?.active_run?.run_id ?? null,
    approvalId
  );
  const planQuery = usePlanQuery(goalId, mayEnter);
  const [session, setSession] = useState(() =>
    createInitialSessionState({ hydration: 'restoring' })
  );
  const [sseAfterSeq, setSseAfterSeq] = useState<number | null>(null);
  const [draftReply, setDraftReply] = useState<ReplyDraft | null>(null);
  const [helpFlow, setHelpFlow] = useState<HelpFlow>('idle');
  const helpFlowRef = useRef(helpFlow);
  helpFlowRef.current = helpFlow;
  const [toast, setToast] = useState<string | null>(null);
  const [leaveTip, setLeaveTip] = useState<string | null>(null);
  const pendingTurnRef = useRef<{ message: string; key: string } | null>(null);
  const helpKeyRef = useRef<string | null>(null);

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 4000);
  }, []);

  const onDraftFinished = useCallback((runId: string, messageId: string) => {
    setDraftReply((previous) =>
      previous?.runId === runId &&
      previous.messageId === messageId &&
      previous.completed &&
      !previous.revealed
        ? { ...previous, revealed: true }
        : previous
    );
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      setSseAfterSeq(null);
      setDraftReply(null);
    });
    if (!threadId) {
      return;
    }
    queueMicrotask(() => {
      setSession(
        createInitialSessionState({ threadId, hydration: 'restoring' })
      );
    });
    pendingTurnRef.current = null;
    helpKeyRef.current = null;
  }, [threadId]);

  useEffect(() => {
    if (!snapshotQuery.data) {
      return;
    }

    queueMicrotask(() => {
      setDraftReply((previous) =>
        draftFromSnapshot(previous, snapshotQuery.data)
      );
      setSession((previous) =>
        applySnapshot(previous, snapshotToSessionInput(snapshotQuery.data))
      );
      setSseAfterSeq((current) =>
        current === null
          ? snapshotQuery.data.last_seq
          : Math.max(current, snapshotQuery.data.last_seq)
      );
    });
  }, [snapshotQuery.data, snapshotQuery.dataUpdatedAt]);

  const snapshotLastSeq = snapshotQuery.data?.last_seq;
  const messagesLastSeq = messagesQuery.data?.last_seq;
  const refetchMessages = messagesQuery.refetch;
  useEffect(() => {
    if (
      snapshotLastSeq !== undefined &&
      messagesLastSeq !== undefined &&
      messagesLastSeq < snapshotLastSeq
    ) {
      void refetchMessages();
    }
  }, [snapshotLastSeq, messagesLastSeq, refetchMessages]);

  useEffect(() => {
    if (snapshotQuery.isError || messagesQuery.isError) {
      queueMicrotask(() => {
        setSession((previous) => ({
          ...previous,
          hydration: 'restore_failed',
        }));
      });
    }
  }, [snapshotQuery.isError, messagesQuery.isError]);

  useEffect(() => {
    if (!hasActiveSlot(session) || !shouldShowLeaveTip()) {
      return;
    }
    markLeaveTipSeen();
    queueMicrotask(() => {
      setLeaveTip(t('leaveWontStop'));
    });
  }, [session, t]);

  const messages = useMemo(() => {
    const projected = messageViewsToMessages(
      messagesQuery.data?.messages ?? [],
      t('helpSystemNote')
    );
    const notices = noticesToMessages(
      snapshotQuery.data?.notices ?? [],
      (kind) =>
        kind === 't05_a'
          ? t('noticeT05ABody')
          : kind === 't05_b'
            ? t('noticeT05BBody')
            : kind === 'limited_help'
              ? t('noticeLimitedHelpBody')
              : t('noticeGeneric')
    );
    return [...projected, ...notices];
  }, [messagesQuery.data, snapshotQuery.data?.notices, t]);

  const refreshAuthority = useCallback(async () => {
    await Promise.all([snapshotQuery.refetch(), messagesQuery.refetch()]);
  }, [snapshotQuery, messagesQuery]);

  const requestHelp = useCallback(async () => {
    if (!threadId) {
      return;
    }
    try {
      const result = await acceptRun.mutateAsync({
        body: { intent: 'request_help', input: {}, context_refs: [] },
        idempotencyKey:
          helpKeyRef.current ?? (helpKeyRef.current = newRunKey()),
      });
      helpKeyRef.current = null;
      setSession((previous) =>
        lockFromAcceptedRun(
          previous,
          result.run_id,
          mapV2RunStatusToStore(result.status)
        )
      );
      void refreshAuthority();
      setHelpFlow('idle');
      showToast(t('helpDone'));
    } catch (error) {
      showToast(
        isRequestTimeout(error) ? t('requestTimeout') : apiErrorMessage(error)
      );
      setHelpFlow('idle');
      void refreshAuthority();
    }
  }, [threadId, acceptRun, showToast, t, apiErrorMessage, refreshAuthority]);

  const onSseEvent = useCallback(
    (event: ClassroomSseEnvelope) => {
      setDraftReply((previous) => applyDraftEvent(previous, event));
      setSession((previous) =>
        event.type === 'snapshot_hint'
          ? { ...previous, sseConnection: 'live' }
          : applySessionEvent(
              { ...previous, sseConnection: 'live' },
              {
                type: event.type,
                event_id: event.event_id,
                seq: event.seq,
                data: {
                  ...event.data,
                  run_id: event.run_id ?? event.data.run_id,
                },
              }
            )
      );
      if (
        event.type === 'snapshot_hint' ||
        event.type.startsWith('run.') ||
        event.type === 'message.committed' ||
        event.type === 'message.aborted' ||
        event.type.startsWith('approval.')
      ) {
        void refreshAuthority();
      }
      if (helpFlowRef.current === 'awaiting_cancel') {
        if (event.type === 'run.cancelled') {
          helpFlowRef.current = 'idle';
          void requestHelp();
        } else if (
          event.type === 'run.completed' ||
          event.type === 'run.failed'
        ) {
          setHelpFlow('race');
        }
      }
    },
    [refreshAuthority, requestHelp]
  );

  const onSseError = useCallback(
    (error: unknown) => {
      setSession((previous) => ({
        ...previous,
        sseConnection: 'reconnecting',
      }));
      if (error instanceof ApiError && error.status === 410) {
        void refreshAuthority();
      }
    },
    [refreshAuthority]
  );

  useClassroomSse({
    threadId,
    enabled: Boolean(
      threadId && snapshotQuery.isSuccess && messagesQuery.isSuccess
    ),
    afterSeq: sseAfterSeq,
    onEvent: onSseEvent,
    onConnectionError: onSseError,
  });

  const capabilities = useMemo(() => {
    const base = deriveComposerCapabilities(session);
    if (!acceptRun.isPending) {
      return base;
    }
    return { ...base, canSend: false, canHelp: false, canStop: false };
  }, [session, acceptRun.isPending]);

  const onSubmitTurn = async (message: string): Promise<boolean> => {
    if (!threadId || !capabilities.canSend) {
      return false;
    }
    setSession((previous) =>
      lockFromAcceptedRun(previous, 'local_pending', 'queued')
    );
    if (pendingTurnRef.current?.message !== message) {
      pendingTurnRef.current = { message, key: newRunKey() };
    }
    try {
      const result = await acceptRun.mutateAsync({
        body: {
          intent: 'user_turn',
          input: { text: message },
          context_refs: [],
        },
        idempotencyKey: pendingTurnRef.current.key,
      });
      pendingTurnRef.current = null;
      setSession((previous) =>
        lockFromAcceptedRun(
          previous,
          result.run_id,
          mapV2RunStatusToStore(result.status)
        )
      );
      void refreshAuthority();
      return true;
    } catch (error) {
      showToast(
        isRequestTimeout(error) ? t('requestTimeout') : apiErrorMessage(error)
      );
      void refreshAuthority();
      return false;
    }
  };

  const onStop = async () => {
    const runId = session.activeRunId;
    if (!runId || runId === 'local_pending') {
      return;
    }
    try {
      const result = await cancelRun.mutateAsync(runId);
      setSession((previous) =>
        applySessionEvent(previous, {
          type:
            result.status === 'cancelled'
              ? 'run.cancelled'
              : 'run.cancellation.requested',
          data: { run_id: result.run_id },
        })
      );
      if (result.status === 'cancelled') {
        if (helpFlowRef.current === 'awaiting_cancel') {
          helpFlowRef.current = 'idle';
          await requestHelp();
        } else {
          void refreshAuthority();
        }
      }
    } catch (error) {
      showToast(
        isRequestTimeout(error) ? t('requestTimeout') : apiErrorMessage(error)
      );
      setHelpFlow('idle');
      void refreshAuthority();
    }
  };

  const onApprovalDecision = async (decision: 'approve' | 'reject') => {
    if (!approval.data) return;
    try {
      await decideApproval.mutateAsync({
        decision,
        expectedVersion: approval.data.version,
      });
      await refreshAuthority();
    } catch (error) {
      showToast(apiErrorMessage(error));
    }
  };

  const onHelp = () => {
    if (hasActiveSlot(session)) {
      setHelpFlow('guide');
    } else if (capabilities.canHelp) {
      void requestHelp();
    }
  };

  if (meQuery.isPending || goalQuery.isPending) {
    return (
      <p
        className="flex items-center gap-2 py-16"
        role="status"
        aria-busy="true"
      >
        <Spinner size="sm" />
        {t('loading')}
      </p>
    );
  }
  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <LoadError
        onRetry={() => void meQuery.refetch()}
        text={apiErrorMessage(meQuery.error)}
      />
    );
  }
  if (!meQuery.isSuccess) {
    return (
      <section className="py-12">
        <h1 className="text-3xl">{tGate('classroomTitle')}</h1>
        <p className="mt-4">{tGate('classroomBody')}</p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
      </section>
    );
  }
  if (goalQuery.isError) {
    return (
      <LoadError
        onRetry={() => void goalQuery.refetch()}
        text={apiErrorMessage(goalQuery.error)}
      />
    );
  }
  if (!mayEnter) {
    return (
      <section className="py-12">
        <h1 className="text-3xl">{t('gateTitle')}</h1>
        <p className="mt-4">{t('gateBody')}</p>
        <LinkButton className="mt-8" href={`/goals/${goalId}`}>
          {t('gateCta')}
        </LinkButton>
      </section>
    );
  }
  if (!goal?.course_version_id) {
    return (
      <LoadError
        onRetry={() => void goalQuery.refetch()}
        text={t('missingCurriculum')}
      />
    );
  }
  if (threadQuery.isPending) {
    return (
      <p className="py-16" role="status" aria-busy="true">
        {t('bootstrapping')}
      </p>
    );
  }
  if (threadQuery.isError) {
    return (
      <LoadError
        onRetry={() => void threadQuery.refetch()}
        text={apiErrorMessage(threadQuery.error)}
      />
    );
  }

  const restoring = snapshotQuery.isPending || messagesQuery.isPending;
  const restoreFailed = snapshotQuery.isError || messagesQuery.isError;
  const currentNodeId = goal.learning_progress?.current_node_id;
  const plan =
    planQuery.data?.phase === 'active' && planQuery.data.plan
      ? planQuery.data.plan
      : syllabusFromUnknown(goal.plan_json);
  const lesson = lessonScriptForNode(plan, currentNodeId);

  return (
    <section className="mx-auto flex h-full min-h-0 w-full max-w-7xl flex-col gap-4 px-4 py-4">
      <header className="shrink-0">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <LinkButton href={`/goals/${goalId}`} variant="ghost">
            {tGoals('backToGoal')}
          </LinkButton>
          <p className="text-sm text-muted" role="status">
            {restoring
              ? t('restoring')
              : session.sseConnection === 'live'
                ? t('sseLive')
                : session.sseConnection === 'reconnecting'
                  ? t('sseReconnecting')
                  : t('sseConnecting')}
          </p>
        </div>
        <h1 className="mt-3 text-2xl md:text-3xl">{t('title')}</h1>
        <p className="mt-1 text-sm text-muted">{goal.raw_text}</p>
        {leaveTip ? (
          <p className="mt-2 text-sm text-muted" role="status">
            {leaveTip}
          </p>
        ) : null}
      </header>
      <div className="grid min-h-0 flex-1 grid-rows-[auto_minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,280px)_minmax(0,1fr)] lg:grid-rows-1">
        <aside className="max-h-48 min-h-0 space-y-4 overflow-y-auto pr-1 lg:max-h-none">
          <Card aria-label={t('teacherRegion')}>
            <Card.Header>
              <Card.Title>{t('teacherTitle')}</Card.Title>
              <Card.Description>{t('teacherHint')}</Card.Description>
            </Card.Header>
            {goal.learning_progress ? (
              <Card.Content className="space-y-2 text-sm">
                <p>
                  {t('learnedWhereLabel')}:{' '}
                  {goal.learning_progress.current_node_title ?? '—'}
                </p>
                <p>
                  {t('completedLabel')}:{' '}
                  {t('completedCount', {
                    completed: goal.learning_progress.completed_count,
                    total: goal.learning_progress.total_count,
                  })}
                </p>
              </Card.Content>
            ) : null}
          </Card>
          {lesson?.lesson_script ? (
            <Card>
              <Card.Header>
                <Card.Title>{t('lessonScriptTitle')}</Card.Title>
              </Card.Header>
              <Card.Content>
                <p className="text-sm whitespace-pre-wrap">
                  {lesson.lesson_script}
                </p>
              </Card.Content>
            </Card>
          ) : null}
        </aside>
        <div className="flex min-h-0 flex-col">
          {approval.data ? (
            <div className="max-h-52 shrink-0 overflow-y-auto">
              <ApprovalPanel
                approval={approval.data}
                busy={decideApproval.isPending}
                onDecide={(decision) => void onApprovalDecision(decision)}
              />
            </div>
          ) : null}
          {restoring ? (
            <p
              className="flex items-center gap-2"
              role="status"
              aria-busy="true"
            >
              <Spinner size="sm" />
              {t('restoring')}
            </p>
          ) : restoreFailed ? (
            <LoadError
              onRetry={() => void refreshAuthority()}
              text={t('restoreFailed')}
            />
          ) : (
            <ClassroomChat
              capabilities={capabilities}
              draftReply={draftReply}
              helping={acceptRun.isPending && helpFlow === 'idle'}
              messages={messages}
              onDraftFinished={onDraftFinished}
              onHelp={onHelp}
              onStop={() => void onStop()}
              onSubmit={onSubmitTurn}
              stopping={cancelRun.isPending}
              submitting={acceptRun.isPending}
              turnPending={hasActiveSlot(session)}
            />
          )}
        </div>
      </div>
      <StopHelpDialog
        open={helpFlow === 'guide' || helpFlow === 'race'}
        mode={helpFlow === 'race' ? 'race_finished' : 'stop_then_help'}
        busy={cancelRun.isPending || acceptRun.isPending}
        onConfirm={() => {
          if (helpFlow === 'race') {
            void requestHelp();
          } else {
            setHelpFlow('awaiting_cancel');
            void onStop();
          }
        }}
        onCancel={() => setHelpFlow('idle')}
      />
      {toast ? (
        <p className="mt-6 text-sm text-muted" role="status">
          {toast}
        </p>
      ) : null}
    </section>
  );
}

function LoadError({ onRetry, text }: { onRetry: () => void; text: string }) {
  const t = useTranslations('classroom');
  return (
    <Alert className="my-12" status="danger">
      <Alert.Indicator />
      <Alert.Content>
        <Alert.Description>{text}</Alert.Description>
        <Button className="mt-3" variant="secondary" onPress={onRetry}>
          {t('retry')}
        </Button>
      </Alert.Content>
    </Alert>
  );
}
