/**
 * Classroom Session Store — single authority for Composer / help / stop (M8 · IX-C1).
 *
 * Rules:
 * - `can_send` / help-send only when there is no active Run / active slot.
 * - `approval.resolved` updates approval substate only; never unlocks alone.
 * - Frontend must not optimistically unlock; recompute from snapshot / events.
 */

export const ACTIVE_RUN_STATUSES = [
  'queued',
  'running',
  'waiting_tool',
  'waiting_approval',
  'cancel_requested',
  'recovering',
] as const;

export type ActiveRunStatus = (typeof ACTIVE_RUN_STATUSES)[number];

export type RunStatus =
  ActiveRunStatus | 'succeeded' | 'failed' | 'cancelled' | 'idle';

export type ApprovalSubstate =
  | 'none'
  | 'pending'
  | 'resolved_approve'
  | 'resolved_reject'
  | 'resolved_expire'
  | 'resolved_cancel';

/** Structured turn outcome for T05 / limited-help projection (R9 consumer). */
export type OutcomeClass =
  'success' | 't05_a_failed' | 't05_b_degraded' | 'limited_help' | null;

export type SessionHydration =
  'idle' | 'restoring' | 'restore_failed' | 'ready';

export type ClassroomSessionState = {
  threadId: string | null;
  hydration: SessionHydration;
  /** Server-authoritative active run id when present. */
  activeRunId: string | null;
  runStatus: RunStatus;
  approval: ApprovalSubstate;
  /** Last structured outcome for notice projection (does not unlock). */
  lastOutcomeClass: OutcomeClass;
  /** Server `can_send` when snapshot provides it; otherwise derived. */
  serverCanSend: boolean | null;
  /** SSE transport only — never treats disconnect as cancel. */
  sseConnection: 'idle' | 'live' | 'reconnecting';
  /** Cursor for resume (Last-Event-ID / after_seq). */
  lastEventId: string | null;
  lastSeq: number | null;
};

export type ComposerCapabilities = {
  canSend: boolean;
  /** Direct request_help without stop-first guide. */
  canHelp: boolean;
  /** Help click → IX-C2 stop-then-help guide (not direct send). */
  helpGuidesStop: boolean;
  canStop: boolean;
  stopLabel: 'stop' | 'stopping' | 'hidden';
  sendDisabledReason:
    | 'none'
    | 'active'
    | 'approval'
    | 'restoring'
    | 'recovering'
    | 'restore_failed';
  /** i18n key fragment under classroom.statusPill.* */
  statusPillKey:
    | null
    | 'restoring'
    | 'queued'
    | 'running'
    | 'waiting_tool'
    | 'waiting_approval'
    | 'stopping'
    | 'stopped'
    | 'recovering'
    | 'reconnecting'
    | 'degraded';
};

export type SessionSnapshotInput = {
  threadId: string;
  activeRunId?: string | null;
  runStatus?: RunStatus | string | null;
  approval?: ApprovalSubstate | string | null;
  canSend?: boolean | null;
  lastEventId?: string | null;
  lastSeq?: number | null;
  outcomeClass?: OutcomeClass;
  hydration?: SessionHydration;
};

export type SessionEventInput = {
  type: string;
  event_id?: string;
  seq?: number;
  data?: Record<string, unknown>;
};

export function createInitialSessionState(
  partial?: Partial<ClassroomSessionState>
): ClassroomSessionState {
  return {
    threadId: null,
    hydration: 'idle',
    activeRunId: null,
    runStatus: 'idle',
    approval: 'none',
    lastOutcomeClass: null,
    serverCanSend: null,
    sseConnection: 'idle',
    lastEventId: null,
    lastSeq: null,
    ...partial,
  };
}

export function isActiveRunStatus(status: RunStatus): boolean {
  return (ACTIVE_RUN_STATUSES as readonly string[]).includes(status);
}

export function hasActiveSlot(state: ClassroomSessionState): boolean {
  if (state.activeRunId && isActiveRunStatus(state.runStatus)) {
    return true;
  }
  // Slot may exist without id during optimistic lock from accept response.
  return isActiveRunStatus(state.runStatus);
}

function normalizeRunStatus(raw: string | null | undefined): RunStatus {
  if (!raw) {
    return 'idle';
  }
  if (raw === 'waiting') {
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
  return known.includes(raw as RunStatus) ? (raw as RunStatus) : 'idle';
}

function normalizeApproval(raw: string | null | undefined): ApprovalSubstate {
  const known: ApprovalSubstate[] = [
    'none',
    'pending',
    'resolved_approve',
    'resolved_reject',
    'resolved_expire',
    'resolved_cancel',
  ];
  return known.includes(raw as ApprovalSubstate)
    ? (raw as ApprovalSubstate)
    : 'none';
}

/**
 * Derive Composer / help / stop matrix (IX-C1). M8: approval resolve ≠ unlock.
 */
export function deriveComposerCapabilities(
  state: ClassroomSessionState
): ComposerCapabilities {
  const base: ComposerCapabilities = {
    canSend: false,
    canHelp: false,
    helpGuidesStop: false,
    canStop: false,
    stopLabel: 'hidden',
    sendDisabledReason: 'none',
    statusPillKey: null,
  };

  if (state.hydration === 'restoring') {
    return {
      ...base,
      sendDisabledReason: 'restoring',
      statusPillKey: 'restoring',
    };
  }
  if (state.hydration === 'restore_failed') {
    return { ...base, sendDisabledReason: 'restore_failed' };
  }

  const active = hasActiveSlot(state);
  const status = state.runStatus;

  // Prefer server can_send when present, but never allow send while slot active
  // (guards against stale/mis-shaped snapshots; AC-M8-01).
  const serverAllows =
    state.serverCanSend == null ? !active : state.serverCanSend && !active;

  if (status === 'cancel_requested') {
    return {
      ...base,
      canStop: true,
      stopLabel: 'stopping',
      sendDisabledReason: 'active',
      statusPillKey: 'stopping',
    };
  }

  // S-06: waiting approval (pending). Resolved+still-active → S-07/S-08 via active branch.
  const awaitingApproval =
    state.approval === 'pending' ||
    (status === 'waiting_approval' &&
      state.approval !== 'resolved_approve' &&
      state.approval !== 'resolved_reject' &&
      state.approval !== 'resolved_expire' &&
      state.approval !== 'resolved_cancel');

  if (awaitingApproval) {
    return {
      ...base,
      canStop: true,
      stopLabel: 'stop',
      sendDisabledReason: 'approval',
      statusPillKey: 'waiting_approval',
    };
  }

  if (status === 'recovering') {
    return {
      ...base,
      canStop: true,
      stopLabel: 'stop',
      sendDisabledReason: 'recovering',
      statusPillKey: 'recovering',
    };
  }

  if (active) {
    const pill: ComposerCapabilities['statusPillKey'] =
      status === 'queued'
        ? 'queued'
        : status === 'waiting_tool'
          ? 'waiting_tool'
          : status === 'waiting_approval'
            ? 'running'
            : 'running';
    // S-07 / S-08: approval may already be resolved; still locked while active.
    return {
      ...base,
      helpGuidesStop: true,
      canStop: true,
      stopLabel: 'stop',
      sendDisabledReason: 'active',
      statusPillKey: pill,
    };
  }

  // Slot released — S-09 / S-11 / idle success paths.
  const pillAfter =
    state.lastOutcomeClass === 't05_b_degraded'
      ? 'degraded'
      : status === 'cancelled'
        ? 'stopped'
        : state.sseConnection === 'reconnecting'
          ? 'reconnecting'
          : null;

  return {
    canSend: serverAllows,
    canHelp: serverAllows,
    helpGuidesStop: false,
    canStop: false,
    stopLabel: 'hidden',
    sendDisabledReason: 'none',
    statusPillKey: pillAfter,
  };
}

export function applySnapshot(
  state: ClassroomSessionState,
  snap: SessionSnapshotInput
): ClassroomSessionState {
  if (
    state.threadId === snap.threadId &&
    state.lastSeq !== null &&
    snap.lastSeq != null &&
    snap.lastSeq < state.lastSeq
  ) {
    return state;
  }
  const runStatus = normalizeRunStatus(snap.runStatus ?? undefined);
  const activeRunId = snap.activeRunId ?? null;
  const released =
    !activeRunId ||
    runStatus === 'idle' ||
    runStatus === 'succeeded' ||
    runStatus === 'failed' ||
    runStatus === 'cancelled';

  return {
    ...state,
    threadId: snap.threadId,
    hydration: snap.hydration ?? 'ready',
    activeRunId: released ? null : activeRunId,
    runStatus: released && !activeRunId ? 'idle' : runStatus,
    approval: normalizeApproval(snap.approval ?? undefined),
    serverCanSend: snap.canSend ?? null,
    lastEventId: snap.lastEventId ?? state.lastEventId,
    lastSeq: snap.lastSeq ?? state.lastSeq,
    lastOutcomeClass:
      snap.outcomeClass !== undefined
        ? snap.outcomeClass
        : state.lastOutcomeClass,
  };
}

/**
 * Apply a public classroom event. `approval.resolved` only updates approval —
 * never clears the active slot (AC-M8-02).
 */
export function applySessionEvent(
  state: ClassroomSessionState,
  event: SessionEventInput
): ClassroomSessionState {
  if (
    typeof event.seq === 'number' &&
    state.lastSeq !== null &&
    event.seq <= state.lastSeq
  ) {
    return state;
  }
  const next = { ...state };
  if (event.event_id && !event.event_id.startsWith('hint_')) {
    next.lastEventId = event.event_id;
  }
  if (typeof event.seq === 'number') {
    next.lastSeq = event.seq;
  }

  const data = event.data ?? {};
  const runId =
    typeof data.run_id === 'string'
      ? data.run_id
      : typeof data.active_run_id === 'string'
        ? data.active_run_id
        : next.activeRunId;

  switch (event.type) {
    case 'run.accepted':
    case 'run.started':
      next.activeRunId = runId;
      next.runStatus = event.type === 'run.accepted' ? 'queued' : 'running';
      next.serverCanSend = false;
      break;
    case 'run.waiting': {
      next.activeRunId = runId;
      const reason =
        typeof data.reason === 'string' ? data.reason : 'waiting_tool';
      next.runStatus =
        reason === 'approval' || reason === 'waiting_approval'
          ? 'waiting_approval'
          : 'waiting_tool';
      if (next.runStatus === 'waiting_approval') {
        next.approval = 'pending';
      }
      next.serverCanSend = false;
      break;
    }
    case 'run.cancellation.requested':
      next.activeRunId = runId;
      next.runStatus = 'cancel_requested';
      next.serverCanSend = false;
      break;
    case 'run.cancelled':
      next.activeRunId = null;
      next.runStatus = 'cancelled';
      next.approval = 'none';
      next.serverCanSend = true;
      break;
    case 'run.completed':
    case 'run.failed': {
      next.activeRunId = null;
      next.runStatus = event.type === 'run.failed' ? 'failed' : 'succeeded';
      next.approval = 'none';
      next.serverCanSend = true;
      next.lastOutcomeClass = readOutcomeClass(data);
      break;
    }
    case 'approval.requested':
      next.approval = 'pending';
      if (!isActiveRunStatus(next.runStatus)) {
        next.runStatus = 'waiting_approval';
      }
      // Do not unlock.
      next.serverCanSend = false;
      break;
    case 'approval.resolved': {
      const decision =
        typeof data.decision === 'string'
          ? data.decision
          : typeof data.result === 'string'
            ? data.result
            : 'approve';
      if (decision === 'reject' || decision === 'rejected') {
        next.approval = 'resolved_reject';
      } else if (decision === 'expire' || decision === 'expired') {
        next.approval = 'resolved_expire';
      } else if (decision === 'cancel' || decision === 'cancelled') {
        next.approval = 'resolved_cancel';
      } else {
        next.approval = 'resolved_approve';
      }
      // M8 hard rule: never clear active slot / never set can_send here.
      break;
    }
    case 'approval.expired':
      next.approval = 'resolved_expire';
      break;
    case 'snapshot_hint':
      // Caller should refetch REST snapshot; store unchanged.
      break;
    default:
      break;
  }

  return next;
}

function readOutcomeClass(data: Record<string, unknown>): OutcomeClass {
  const raw =
    typeof data.outcome_class === 'string'
      ? data.outcome_class
      : typeof data.outcome === 'string'
        ? data.outcome
        : typeof data.notice_code === 'string'
          ? data.notice_code
          : null;
  if (
    raw === 't05_a_failed' ||
    raw === 'authority_unavailable' ||
    raw === 'failed_authority' ||
    raw === 'failed'
  ) {
    return 't05_a_failed';
  }
  if (
    raw === 't05_b_degraded' ||
    raw === 'degraded' ||
    raw === 'succeeded_degraded'
  ) {
    return 't05_b_degraded';
  }
  if (raw === 'limited_help' || raw === 'limited') {
    return 'limited_help';
  }
  if (raw === 'success' || raw === 'succeeded' || raw === 'completed') {
    return 'success';
  }
  return null;
}

/** Mark local lock when a run is accepted (server response) — lock only. */
export function lockFromAcceptedRun(
  state: ClassroomSessionState,
  runId: string,
  status: RunStatus = 'queued'
): ClassroomSessionState {
  return {
    ...state,
    activeRunId: runId,
    runStatus: status,
    serverCanSend: false,
  };
}

/** Release slot only from terminal authority (snapshot / completed events). */
export function releaseSlotFromAuthority(
  state: ClassroomSessionState,
  outcome?: OutcomeClass
): ClassroomSessionState {
  return {
    ...state,
    activeRunId: null,
    runStatus: 'idle',
    approval: 'none',
    serverCanSend: true,
    lastOutcomeClass: outcome ?? state.lastOutcomeClass,
  };
}
