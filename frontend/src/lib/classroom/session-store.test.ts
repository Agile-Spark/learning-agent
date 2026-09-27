import { describe, expect, it } from 'vitest';
import {
  applySessionEvent,
  applySnapshot,
  createInitialSessionState,
  deriveComposerCapabilities,
  hasActiveSlot,
  lockFromAcceptedRun,
} from '@/lib/classroom/session-store';

describe('classroom session store · M8 / IX-C1', () => {
  it('AC-M8-01 active 占用时 can_send=false', () => {
    const state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_1',
      activeRunId: 'run_1',
      runStatus: 'running',
      canSend: true, // stale server flag must not unlock
    });
    expect(hasActiveSlot(state)).toBe(true);
    const caps = deriveComposerCapabilities(state);
    expect(caps.canSend).toBe(false);
    expect(caps.canHelp).toBe(false);
    expect(caps.helpGuidesStop).toBe(true);
    expect(caps.canStop).toBe(true);
  });

  it('AC-M8-02 approval.resolved 不单独解锁（S-07）', () => {
    let state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_1',
      activeRunId: 'run_1',
      runStatus: 'waiting_approval',
      approval: 'pending',
      canSend: false,
    });
    state = applySessionEvent(state, {
      type: 'approval.resolved',
      event_id: 'evt_1',
      data: { decision: 'approve', run_id: 'run_1' },
    });
    expect(state.approval).toBe('resolved_approve');
    expect(state.activeRunId).toBe('run_1');
    expect(hasActiveSlot(state)).toBe(true);
    const caps = deriveComposerCapabilities(state);
    expect(caps.canSend).toBe(false);
    expect(caps.canHelp).toBe(false);
    expect(caps.statusPillKey).not.toBeNull();
  });

  it('S-08 reject／expire 在占用释放前仍禁用', () => {
    let state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_1',
      activeRunId: 'run_1',
      runStatus: 'cancel_requested',
      approval: 'pending',
    });
    state = applySessionEvent(state, {
      type: 'approval.resolved',
      event_id: 'evt_2',
      data: { decision: 'expire' },
    });
    expect(state.approval).toBe('resolved_expire');
    const caps = deriveComposerCapabilities(state);
    expect(caps.canSend).toBe(false);
    expect(caps.canHelp).toBe(false);
    expect(caps.stopLabel).toBe('stopping');
  });

  it('S-09 占用释放后才恢复可发', () => {
    let state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_1',
      activeRunId: 'run_1',
      runStatus: 'running',
    });
    state = applySessionEvent(state, {
      type: 'approval.resolved',
      event_id: 'evt_3',
      data: { decision: 'approve' },
    });
    expect(deriveComposerCapabilities(state).canSend).toBe(false);
    state = applySessionEvent(state, {
      type: 'run.completed',
      event_id: 'evt_4',
      data: { outcome_class: 'success' },
    });
    expect(state.activeRunId).toBeNull();
    const caps = deriveComposerCapabilities(state);
    expect(caps.canSend).toBe(true);
    expect(caps.canHelp).toBe(true);
    expect(caps.stopLabel).toBe('hidden');
  });

  it('cancel_requested 禁止放开求助', () => {
    const state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_1',
      activeRunId: 'run_1',
      runStatus: 'cancel_requested',
    });
    const caps = deriveComposerCapabilities(state);
    expect(caps.canHelp).toBe(false);
    expect(caps.helpGuidesStop).toBe(false);
  });

  it('accept run 仅加锁不乐观解锁', () => {
    let state = createInitialSessionState({
      threadId: 'thr_1',
      hydration: 'ready',
      serverCanSend: true,
    });
    expect(deriveComposerCapabilities(state).canSend).toBe(true);
    state = lockFromAcceptedRun(state, 'run_9', 'queued');
    expect(deriveComposerCapabilities(state).canSend).toBe(false);
  });

  it('旧快照不能把已完成的 Run 恢复为排队中', () => {
    let state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_1',
      activeRunId: 'run_1',
      runStatus: 'queued',
      canSend: false,
      lastSeq: 1,
    });
    state = applySessionEvent(state, {
      type: 'run.completed',
      seq: 3,
      data: { run_id: 'run_1' },
    });
    state = applySnapshot(state, {
      threadId: 'thr_1',
      activeRunId: 'run_1',
      runStatus: 'queued',
      canSend: false,
      lastSeq: 1,
    });
    expect(state.activeRunId).toBeNull();
    expect(deriveComposerCapabilities(state).canSend).toBe(true);
  });

  it('旧 SSE 事件不能把已完成的 Run 恢复为排队中', () => {
    const state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_1',
      activeRunId: null,
      runStatus: 'idle',
      canSend: true,
      lastSeq: 3,
    });
    const replayed = applySessionEvent(state, {
      type: 'run.accepted',
      seq: 1,
      data: { run_id: 'run_1' },
    });
    expect(replayed).toBe(state);
    expect(replayed.lastSeq).toBe(3);
    expect(deriveComposerCapabilities(replayed).canSend).toBe(true);
  });

  it('同水位的权威快照能清除延迟响应留下的排队状态', () => {
    let state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_1',
      activeRunId: null,
      runStatus: 'idle',
      canSend: true,
      lastSeq: 3,
    });
    state = lockFromAcceptedRun(state, 'run_1', 'queued');
    state = applySnapshot(state, {
      threadId: 'thr_1',
      activeRunId: null,
      runStatus: 'idle',
      canSend: true,
      lastSeq: 3,
    });
    expect(state.activeRunId).toBeNull();
    expect(deriveComposerCapabilities(state).canSend).toBe(true);
  });

  it('T05-B outcome 在释放后投影 degraded pill，不禁止发送', () => {
    let state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_1',
      activeRunId: 'run_1',
      runStatus: 'running',
    });
    state = applySessionEvent(state, {
      type: 'run.completed',
      event_id: 'evt_b',
      data: { outcome_class: 't05_b_degraded' },
    });
    const caps = deriveComposerCapabilities(state);
    expect(caps.canSend).toBe(true);
    expect(caps.statusPillKey).toBe('degraded');
    expect(state.lastOutcomeClass).toBe('t05_b_degraded');
  });
});
