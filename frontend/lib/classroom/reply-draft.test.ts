import { describe, expect, it } from 'vitest';
import {
  applyDraftEvent,
  draftFromSnapshot,
  splitGraphemes,
} from '@/lib/classroom/reply-draft';
import type { ClassroomSseEnvelope } from '@/lib/schemas/classroom';
import type { ClassroomV2Snapshot } from '@/lib/schemas/classroom-v2';

function event(
  type: string,
  seq: number,
  data: Record<string, unknown> = {}
): ClassroomSseEnvelope {
  return {
    event_id: `evt_${seq}`,
    thread_id: 'thread_1',
    seq,
    type,
    run_id: 'run_1',
    data,
  };
}

const identity = { message_id: 'msg_1', attempt_no: 1 };

describe('classroom reply draft', () => {
  it('按用户可见字符拆分中文和组合表情', () => {
    expect(splitGraphemes('你好👩‍💻')).toEqual(['你', '好', '👩‍💻']);
  });

  it('按 UTF-8 offset 累加增量并忽略重放', () => {
    const started = applyDraftEvent(
      null,
      event('message.started', 3, identity)
    );
    const first = applyDraftEvent(
      started,
      event('message.part.delta', 4, { ...identity, offset: 0, delta: '你' })
    );
    expect(first?.text).toBe('你');
    expect(
      applyDraftEvent(
        first,
        event('message.part.delta', 4, { ...identity, offset: 0, delta: '你' })
      )
    ).toEqual(first);
    expect(
      applyDraftEvent(
        first,
        event('message.part.delta', 5, { ...identity, offset: 3, delta: '好' })
      )?.text
    ).toBe('你好');
    expect(
      applyDraftEvent(
        first,
        event('message.part.delta', 5, { ...identity, offset: 1, delta: '错' })
      )
    ).toBeNull();
    expect(
      applyDraftEvent(first, event('run.completed', 6, { message: '你好！' }))
    ).toMatchObject({ text: '你好！', completed: true });
  });

  it('从权威快照恢复，并在终态和新 attempt 收起草稿', () => {
    const snapshot = {
      thread_id: 'thread_1',
      goal_id: 'goal_1',
      curriculum_version: 'cv_1',
      business_version: 1,
      last_seq: 8,
      can_send: false,
      messages: [],
      notices: [],
      recent_events: [],
      active_run: {
        run_id: 'run_1',
        attempt_no: 1,
        status: 'running',
        cancel_requested: false,
      },
      draft: {
        run_id: 'run_1',
        message_id: 'msg_1',
        attempt_no: 1,
        text: '你好',
      },
    } satisfies ClassroomV2Snapshot;
    const draft = draftFromSnapshot(null, snapshot);
    expect(draft?.text).toBe('你好');
    expect(
      draftFromSnapshot(draft, { ...snapshot, last_seq: 7, draft: null })
    ).toEqual(draft);
    expect(
      draftFromSnapshot(draft, { ...snapshot, last_seq: 9, active_run: null })
    ).toBeNull();
    expect(
      draftFromSnapshot(draft, {
        ...snapshot,
        last_seq: 9,
        active_run: null,
        messages: [
          {
            type: 'message.committed',
            run_id: 'run_1',
            content: '你好！',
          },
        ],
      })
    ).toMatchObject({ text: '你好！', completed: true });
    expect(
      applyDraftEvent(
        draft,
        event('message.started', 9, {
          message_id: 'msg_2',
          attempt_no: 2,
        })
      )?.text
    ).toBe('');
    expect(applyDraftEvent(draft, event('run.failed', 9))).toBeNull();
  });
});
