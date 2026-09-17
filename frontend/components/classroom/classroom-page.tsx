'use client';

import { useCallback, useMemo, useState } from 'react';
import Link from 'next/link';
import { ClassroomComposer } from '@/components/classroom/composer';
import { MessageList } from '@/components/classroom/message-list';
import { TeacherPanel } from '@/components/classroom/teacher-panel';
import { useClassroomSse } from '@/hooks/use-classroom-sse';
import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import {
  useClassroomBootstrapQuery,
  useClassroomHelpMutation,
  useClassroomThreadQuery,
  useClassroomTurnMutation,
  useDevLoginMutation,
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

function isDevLoginEnabled(): boolean {
  if (process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN === 'true') {
    return true;
  }
  return process.env.NODE_ENV === 'development';
}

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
  const [toast, setToast] = useState<string | null>(null);
  const [messages, setMessages] = useState<ClassroomChatMessage[]>([]);
  const [sseStatus, setSseStatus] = useState<'idle' | 'live' | 'reconnecting'>(
    'idle'
  );
  const showDevLogin = isDevLoginEnabled();

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const goalQuery = useGoalQuery(goalId, authenticated);
  const loginMutation = useDevLoginMutation();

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
    () => goal?.raw_text?.trim() || copy.classroom.title,
    [goal?.raw_text]
  );

  const onDevLogin = () => {
    loginMutation.mutate(
      { display_name: '本地学习者' },
      {
        onError: (err) => {
          showToast(userMessageFromApiError(err));
        },
      }
    );
  };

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
          showToast(userMessageFromApiError(err));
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
        showToast(copy.classroom.helpDone);
        setMessages((prev) =>
          upsertMessage(prev, {
            id: `help_${Date.now()}`,
            role: 'system',
            text: copy.classroom.helpSystemNote,
          })
        );
        void threadQuery.refetch();
      },
      onError: (err) => {
        showToast(userMessageFromApiError(err));
      },
    });
  };

  if (meQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{copy.classroom.loading}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {userMessageFromApiError(meQuery.error) || copy.classroom.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void meQuery.refetch();
          }}
        >
          {copy.classroom.retry}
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
          ← {copy.goals.backToGoal}
        </Link>
        <h1 className="mt-6 text-4xl">{copy.classroom.signedOutTitle}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {copy.classroom.signedOutBody}
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          {showDevLogin ? (
            <button
              type="button"
              className="rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
              disabled={loginMutation.isPending}
              onClick={onDevLogin}
            >
              {loginMutation.isPending ? copy.me.loggingIn : copy.me.devLogin}
            </button>
          ) : null}
          <Link
            href="/"
            className="rounded-full border border-black/15 px-5 py-3"
          >
            {copy.goals.goHome}
          </Link>
        </div>
      </section>
    );
  }

  if (goalQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{copy.classroom.loading}</p>
      </section>
    );
  }

  if (goalQuery.isError) {
    return (
      <section className="py-12" role="alert">
        <Link href="/goals" className="text-sm text-[var(--accent)]">
          ← {copy.goals.backToList}
        </Link>
        <p className="mt-8 text-red-800">
          {userMessageFromApiError(goalQuery.error) || copy.classroom.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void goalQuery.refetch();
          }}
        >
          {copy.classroom.retry}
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
          ← {copy.goals.backToGoal}
        </Link>
        <h1 className="mt-6 text-4xl">{copy.classroom.gateTitle}</h1>
        <p className="mt-4 max-w-xl text-[var(--muted)]">
          {copy.classroom.gateBody}
        </p>
        <Link
          href={`/goals/${goalId}`}
          className="mt-8 inline-block rounded-full bg-[var(--accent)] px-5 py-3 text-white"
        >
          {copy.classroom.gateCta}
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
          ← {copy.goals.backToGoal}
        </Link>
        <p className="mt-8 text-[var(--muted)]">
          {copy.classroom.bootstrapping}
        </p>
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
          ← {copy.goals.backToGoal}
        </Link>
        <p className="mt-8 text-red-800">
          {bootstrapQuery.error
            ? userMessageFromApiError(bootstrapQuery.error)
            : copy.classroom.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void bootstrapQuery.refetch();
          }}
        >
          {copy.classroom.retry}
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
          ← {copy.goals.backToGoal}
        </Link>
        <p className="text-xs text-[var(--muted)]" role="status">
          {sseStatus === 'live'
            ? copy.classroom.sseLive
            : sseStatus === 'reconnecting'
              ? copy.classroom.sseReconnecting
              : copy.classroom.sseConnecting}
        </p>
      </div>

      <h1 className="mt-6 max-w-3xl text-3xl leading-tight md:text-4xl">
        {copy.classroom.title}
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
