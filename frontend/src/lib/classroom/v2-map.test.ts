import { describe, expect, it } from 'vitest';
import { classroomV2EventsUrl } from '@/lib/api/classroom-v2';
import {
  applySnapshot,
  createInitialSessionState,
  deriveComposerCapabilities,
} from '@/lib/classroom/session-store';
import {
  mapV2RunStatusToStore,
  messageViewsToMessages,
  noticesToMessages,
  snapshotToSessionInput,
} from '@/lib/classroom/v2-map';
import {
  classroomV2MessagesPageSchema,
  classroomV2SnapshotSchema,
} from '@/lib/schemas/classroom-v2';

describe('classroom v2 map · IMP-5d 短注', () => {
  it('snapshot can_send／active_run 映射到 Store', () => {
    const snap = classroomV2SnapshotSchema.parse({
      thread_id: 'thr_1',
      goal_id: 'goal_1',
      curriculum_version: 'cv1',
      business_version: 0,
      last_seq: 7,
      can_send: false,
      can_send_block_reason: 'RUN_IN_FLIGHT',
      active_run: {
        run_id: 'run_1',
        status: 'running',
        cancel_requested: false,
      },
      notices: [],
      recent_events: [],
    });
    const input = snapshotToSessionInput(snap);
    const state = applySnapshot(createInitialSessionState(), input);
    expect(state.activeRunId).toBe('run_1');
    expect(state.serverCanSend).toBe(false);
    expect(state.lastSeq).toBe(7);
    expect(deriveComposerCapabilities(state).canSend).toBe(false);
  });

  it('waiting + approval → waiting_approval', () => {
    expect(mapV2RunStatusToStore('waiting', { kind: 'approval' })).toBe(
      'waiting_approval'
    );
    expect(mapV2RunStatusToStore('waiting', null)).toBe('waiting_tool');
  });

  it('notices 投影为对话内 notice', () => {
    const msgs = noticesToMessages(
      [{ seq: 3, notice_code: 't05_b_optional_missing' }],
      (kind) => (kind === 't05_b' ? '已讲解，但缺少部分可选上下文' : '提示')
    );
    expect(msgs).toHaveLength(1);
    expect(msgs[0]?.role).toBe('notice');
    expect(msgs[0]?.noticeKind).toBe('t05_b');
  });

  it('projects committed messages and help without implying execution success', () => {
    const page = classroomV2MessagesPageSchema.parse({
      thread_id: 'thr_1',
      last_seq: 3,
      before_seq: 4,
      messages: [
        {
          seq: 1,
          event_id: 'evt_1',
          type: 'message.accepted',
          role: 'user',
          content: 'hello',
        },
        {
          seq: 2,
          event_id: 'evt_2',
          type: 'message.accepted',
          role: 'user',
          data: { intent: 'request_help' },
        },
        {
          seq: 3,
          event_id: 'evt_3',
          type: 'message.committed',
          role: 'assistant',
          run_id: 'run_1',
          content: 'Hint only',
        },
      ],
    });
    expect(messageViewsToMessages(page.messages, 'Help requested')).toEqual([
      { id: 'evt_1', role: 'user', text: 'hello' },
      { id: 'evt_2', role: 'system', text: 'Help requested' },
      { id: 'evt_3', role: 'assistant', text: 'Hint only', runId: 'run_1' },
    ]);
  });

  it('SSE URL 带 after_seq', () => {
    const url = classroomV2EventsUrl('thr_1', 12);
    expect(url).toContain('/api/v2/classroom/threads/thr_1/events');
    expect(url).toContain('after_seq=12');
  });
});
