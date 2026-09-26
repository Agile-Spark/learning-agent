/**
 * Map 玄武 v2 snapshot / journal → Session Store inputs（禁削弱 can_send）.
 */
import type {
  OutcomeClass,
  RunStatus,
  SessionEventInput,
  SessionSnapshotInput,
} from '@/lib/classroom/session-store';
import type {
  ClassroomChatMessage,
  ClassroomNoticeKind,
} from '@/lib/schemas/classroom';
import type {
  ClassroomV2JournalEvent,
  ClassroomV2MessageView,
  ClassroomV2Notice,
  ClassroomV2Snapshot,
} from '@/lib/schemas/classroom-v2';

export function messageViewsToMessages(
  views: ClassroomV2MessageView[],
  helpText: string
): ClassroomChatMessage[] {
  return views.flatMap((view) => {
    const text = view.content?.trim();
    if (view.data.intent === 'request_help') {
      return [{ id: view.event_id, role: 'system' as const, text: helpText }];
    }
    if (!text || !view.role) {
      return [];
    }
    return [
      {
        id: view.event_id,
        role: view.role === 'notice' ? ('notice' as const) : view.role,
        text,
        ...(view.run_id ? { runId: view.run_id } : {}),
      },
    ];
  });
}

/** Backend `waiting` → IX waiting_tool｜waiting_approval. */
export function mapV2RunStatusToStore(
  status: string | null | undefined,
  waiting?: Record<string, unknown> | null
): RunStatus {
  if (!status) {
    return 'idle';
  }
  if (status === 'waiting') {
    const kind =
      typeof waiting?.kind === 'string'
        ? waiting.kind
        : typeof waiting?.reason === 'string'
          ? waiting.reason
          : null;
    if (kind === 'approval' || kind === 'waiting_approval') {
      return 'waiting_approval';
    }
    return 'waiting_tool';
  }
  const known: RunStatus[] = [
    'queued',
    'running',
    'waiting_tool',
    'waiting_approval',
    'cancel_requested',
    'recovering',
    'succeeded',
    'failed',
    'cancelled',
    'idle',
  ];
  return known.includes(status as RunStatus) ? (status as RunStatus) : 'idle';
}

export function mapV2OutcomeToClass(
  outcome: string | null | undefined
): OutcomeClass {
  if (outcome === 'limited') {
    return 'limited_help';
  }
  if (outcome === 'failed') {
    return 't05_a_failed';
  }
  if (outcome === 'completed') {
    return 'success';
  }
  return null;
}

export function snapshotToSessionInput(
  snap: ClassroomV2Snapshot
): SessionSnapshotInput {
  const active = snap.active_run ?? null;
  return {
    threadId: snap.thread_id,
    hydration: 'ready',
    activeRunId: active?.run_id ?? null,
    runStatus: active
      ? mapV2RunStatusToStore(active.status, snap.waiting)
      : 'idle',
    canSend: snap.can_send,
    lastSeq: snap.last_seq,
    lastEventId: snap.recent_events.at(-1)?.event_id ?? null,
    outcomeClass: mapV2OutcomeToClass(active?.outcome ?? null),
    approval:
      mapV2RunStatusToStore(active?.status, snap.waiting) === 'waiting_approval'
        ? 'pending'
        : 'none',
  };
}

export function journalEventToSessionEvent(
  event: ClassroomV2JournalEvent
): SessionEventInput {
  return {
    type: event.type,
    event_id: event.event_id,
    seq: event.seq,
    data: {
      ...event.data,
      run_id: event.run_id ?? event.data.run_id,
    },
  };
}

export function noticeCodeToKind(code: string): ClassroomNoticeKind {
  const c = code.toLowerCase();
  if (c.includes('t05_a') || c.includes('authority')) {
    return 't05_a';
  }
  if (c.includes('t05_b') || c.includes('degrad') || c.includes('optional')) {
    return 't05_b';
  }
  if (c.includes('limited')) {
    return 'limited_help';
  }
  return 'generic';
}

/** Project snapshot notices into conversation bubbles (主投影，非仅 toast). */
export function noticesToMessages(
  notices: ClassroomV2Notice[],
  fallbackText: (kind: ClassroomNoticeKind, code: string) => string
): ClassroomChatMessage[] {
  return notices.map((n, index) => {
    const kind = noticeCodeToKind(n.notice_code);
    const text = n.text?.trim() || fallbackText(kind, n.notice_code);
    return {
      id: `notice_seq_${n.seq ?? index}_${n.notice_code}`,
      role: 'notice' as const,
      text,
      noticeKind: kind,
    };
  });
}
