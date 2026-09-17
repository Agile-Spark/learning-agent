'use client';

import { useCallback, useMemo, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { ClassroomComposer } from '@/components/classroom/composer';
import { MessageList } from '@/components/classroom/message-list';
import { TeacherPanel } from '@/components/classroom/teacher-panel';
import { LocaleSwitcher } from '@/components/i18n/locale-switcher';
import { useClassroomSse } from '@/hooks/use-classroom-sse';
import { Link, usePathname } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useClassroomBootstrapQuery,
  useClassroomHelpMutation,
  useClassroomThreadQuery,
  useClassroomTurnMutation,
  useGoalQuery,
  useMeQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import {
  type ClassroomChatMessage,
  type ClassroomPhase,
  type ClassroomSseEnvelope,
  type ClassroomThreadResponse,
} from '@/lib/schemas/classroom';
import { canEnterClassroom } from '@/lib/schemas/goals';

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
  // Replace optimistic local bubbles when durable SSE/REST arrives with same text.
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
  // Dedupe identical assistant text from REST+SSE race (different ids).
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
  const [messages, setMessages] = useState<ClassroomChatMessage[]>([]);
  const [sseStatus, setSseStatus] = useState<'idle' | 'live' | 'reconnecting'>(
    'idle'
  );

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const goalQuery = useGoalQuery(goalId, authenticated);

  const goal = goalQuery.data;
  const mayEnter = Boolean(goal && canEnterClassroom(goal.status));

  const bootstrapQuery = useClassroomBootstrapQuery(goalId, mayEnter);
  const threadId = bootstrapQuery.data?.id ?? null;

  const threadQuery = useClassroomThreadQuery(threadId, Boolean(threadId));
  const thread: ClassroomThreadResponse | undefined =
    threadQuery.data ?? bootstrapQuery.data;

  const turnMutation = useClassroomTurnMutation(threadId ?? '');
  const helpMutation = useClassroomHelpMutation(threadId ?? '');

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
          setMessages((prev) =>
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
          setMessages((prev) =>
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
    [threadQuery]
  );

  const onSseError = useCallback(() => {
    setSseStatus('reconnecting');
  }, []);

  useClassroomSse({
    threadId,
    enabled: Boolean(threadId),
    onEvent: onSseEvent,
    onConnectionError: onSseError,
  });

  const phase: ClassroomPhase = thread?.phase ?? 'TEACHING';

  const goalTitle = useMemo(
    () => goal?.raw_text?.trim() || t('title'),
    [goal?.raw_text, t]
  );

  const onSubmitTurn = (message: string) => {
    if (!threadId) {
      return;
    }
    const localId = `local_user_${Date.now()}`;
    setMessages((prev) =>
      upsertMessage(prev, { id: localId, role: 'user', text: message })
    );
    turnMutation.mutate(
      { message },
      {
        onSuccess: (res) => {
          setMessages((prev) =>
            upsertMessage(prev, {
              id: `local_assistant_${res.turn_id}`,
              role: 'assistant',
              text: res.assistant_message,
            })
          );
          void threadQuery.refetch();
        },
        onError: (err) => {
          showToast(apiErrorMessage(err));
        },
      }
    );
  };

  const onHelp = () => {
    if (!threadId) {
      return;
    }
    helpMutation.mutate(undefined, {
      onSuccess: () => {
        showToast(t('helpDone'));
        setMessages((prev) =>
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
        <Link
          href={`/goals/${goalId}`}
          className="text-sm text-[var(--accent)]"
        >
          ← {tGoals('backToGoal')}
        </Link>
        <h1 className="mt-6 text-4xl">{tGate('classroomTitle')}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {tGate('classroomBody')}
        </p>
        <AuthGateActions returnPath={pathname} showHomeLink className="mt-8" />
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
        <Link href="/goals" className="text-sm text-[var(--accent)]">
          ← {tGoals('backToList')}
        </Link>
        <p className="mt-8 text-red-800">
          {apiErrorMessage(goalQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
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
        <Link
          href={`/goals/${goalId}`}
          className="text-sm text-[var(--accent)]"
        >
          ← {tGoals('backToGoal')}
        </Link>
        <h1 className="mt-6 text-4xl">{t('gateTitle')}</h1>
        <p className="mt-4 max-w-xl text-[var(--muted)]">{t('gateBody')}</p>
        <Link
          href={`/goals/${goalId}`}
          className="mt-8 inline-block rounded-full bg-[var(--accent)] px-5 py-3 text-white"
        >
          {t('gateCta')}
        </Link>
      </section>
    );
  }

  if (bootstrapQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <Link
          href={`/goals/${goalId}`}
          className="text-sm text-[var(--accent)]"
        >
          ← {tGoals('backToGoal')}
        </Link>
        <p className="mt-8 text-[var(--muted)]">{t('bootstrapping')}</p>
      </section>
    );
  }

  if (bootstrapQuery.isError || !thread) {
    return (
      <section className="py-12" role="alert">
        <Link
          href={`/goals/${goalId}`}
          className="text-sm text-[var(--accent)]"
        >
          ← {tGoals('backToGoal')}
        </Link>
        <p className="mt-8 text-red-800">
          {bootstrapQuery.error
            ? apiErrorMessage(bootstrapQuery.error)
            : t('loadError')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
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
    <section className="py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href={`/goals/${goalId}`}
          className="text-sm text-[var(--accent)]"
        >
          ← {tGoals('backToGoal')}
        </Link>
        <div className="flex items-center gap-4">
          <LocaleSwitcher />
          <p className="text-xs text-[var(--muted)]" role="status">
            {sseStatus === 'live'
              ? t('sseLive')
              : sseStatus === 'reconnecting'
                ? t('sseReconnecting')
                : t('sseConnecting')}
          </p>
        </div>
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
        />

        <div className="flex min-h-[420px] flex-col gap-4">
          <MessageList messages={displayMessages} />
          <ClassroomComposer
            disabled={turnMutation.isPending || helpMutation.isPending}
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
