/**
 * IMP-7a · TC-IX-A6-01～03 夹具挂载（Store 断言骨架）
 * ≠ YZ／COND-MJ 全绿；≠ 浏览器 E2E。
 */
import { describe, expect, it } from 'vitest';
import {
  applySessionEvent,
  applySnapshot,
  createInitialSessionState,
  deriveComposerCapabilities,
  hasActiveSlot,
} from '@/lib/classroom/session-store';

describe('IMP-7a · TC-IX-A6 Store 夹具', () => {
  it('TC-IX-A6-01：approval.resolved(approve) + 仍 active → can_send=false', () => {
    let state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_ix_a6',
      activeRunId: 'run_1',
      runStatus: 'waiting_approval',
      approval: 'pending',
      canSend: false,
    });
    state = applySessionEvent(state, {
      type: 'approval.resolved',
      event_id: 'evt_a6_01',
      data: { decision: 'approve', run_id: 'run_1' },
    });
    expect(state.approval).toBe('resolved_approve');
    expect(hasActiveSlot(state)).toBe(true);
    const caps = deriveComposerCapabilities(state);
    expect(caps.canSend).toBe(false);
    expect(caps.canHelp).toBe(false);
  });

  it('TC-IX-A6-02：reject／expire 后 slot 未释放 → 仍禁用', () => {
    let state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_ix_a6',
      activeRunId: 'run_1',
      runStatus: 'cancel_requested',
      approval: 'pending',
    });
    state = applySessionEvent(state, {
      type: 'approval.resolved',
      event_id: 'evt_a6_02',
      data: { decision: 'expire' },
    });
    expect(state.approval).toBe('resolved_expire');
    const caps = deriveComposerCapabilities(state);
    expect(caps.canSend).toBe(false);
    expect(caps.canHelp).toBe(false);
  });

  it('TC-IX-A6-03：占用释放／终态后可发', () => {
    let state = applySnapshot(createInitialSessionState(), {
      threadId: 'thr_ix_a6',
      activeRunId: 'run_1',
      runStatus: 'running',
    });
    state = applySessionEvent(state, {
      type: 'approval.resolved',
      event_id: 'evt_a6_03a',
      data: { decision: 'approve' },
    });
    expect(deriveComposerCapabilities(state).canSend).toBe(false);
    state = applySessionEvent(state, {
      type: 'run.completed',
      event_id: 'evt_a6_03b',
      data: { outcome_class: 'success' },
    });
    expect(state.activeRunId).toBeNull();
    const caps = deriveComposerCapabilities(state);
    expect(caps.canSend).toBe(true);
    expect(caps.canHelp).toBe(true);
  });
});
