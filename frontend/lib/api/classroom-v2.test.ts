import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  acceptClassroomV2Run,
  createClassroomV2Thread,
  listClassroomV2Messages,
} from '@/lib/api/classroom-v2';
import { classroomV2MessagesPageSchema } from '@/lib/schemas/classroom-v2';

describe('classroom v2 messages · IMP-18d', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('creates a reusable thread and accepts a Run on v2 with an idempotency key', async () => {
    const calls: { url: string; options: RequestInit }[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, options: RequestInit) => {
        calls.push({ url: String(input), options });
        const body =
          calls.length === 1
            ? {
                thread_id: 'cth_1',
                goal_id: 'goal_1',
                curriculum_version: 'cv1',
                business_version: 0,
                active_run_id: null,
                event_head: 0,
              }
            : {
                run_id: 'run_1',
                thread_id: 'cth_1',
                status: 'queued',
                task_semantics: 'general_tutor',
                attempt_no: 0,
                replayed: false,
              };
        return new Response(JSON.stringify(body), {
          status: calls.length === 1 ? 201 : 202,
          headers: { 'content-type': 'application/json' },
        });
      })
    );

    const thread = await createClassroomV2Thread({
      goal_id: 'goal_1',
      curriculum_version: 'cv1',
    });
    const run = await acceptClassroomV2Run(
      thread.thread_id,
      { intent: 'user_turn', input: { text: 'hello' }, context_refs: [] },
      { headers: { 'Idempotency-Key': 'turn-1' } }
    );

    expect(thread.thread_id).toBe('cth_1');
    expect(run.status).toBe('queued');
    expect(calls.map(({ url }) => url)).toEqual([
      'http://127.0.0.1:3001/api/v2/classroom/threads',
      'http://127.0.0.1:3001/api/v2/classroom/threads/cth_1/runs',
    ]);
    expect((calls[1]?.options.headers as Headers).get('Idempotency-Key')).toBe(
      'turn-1'
    );
    expect(calls[1]?.options.credentials).toBe('include');
  });

  it('MessagesPage schema 解析契约字段', () => {
    const page = classroomV2MessagesPageSchema.parse({
      thread_id: 'cth_1',
      last_seq: 5,
      before_seq: 6,
      has_more: true,
      messages: [
        {
          seq: 3,
          event_id: 'evt_3',
          type: 'message.accepted',
          role: 'user',
          content: 'hello',
          run_id: 'run_1',
        },
        {
          seq: 5,
          event_id: 'evt_5',
          type: 'message.committed',
          role: 'assistant',
          content: 'world',
        },
      ],
    });
    expect(page.thread_id).toBe('cth_1');
    expect(page.before_seq).toBe(6);
    expect(page.has_more).toBe(true);
    expect(page.messages).toHaveLength(2);
    expect(page.messages[0]?.role).toBe('user');
    expect(page.messages[0]?.parts).toEqual([]);
    expect(page.messages[1]?.data).toEqual({});
  });

  it('listClassroomV2Messages 附 before_seq／limit 并校验响应', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      expect(url).toContain('/api/v2/classroom/threads/cth_page/messages');
      expect(url).toContain('before_seq=10');
      expect(url).toContain('limit=3');
      return {
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({
          thread_id: 'cth_page',
          last_seq: 12,
          before_seq: 10,
          has_more: false,
          messages: [
            {
              seq: 8,
              event_id: 'evt_8',
              type: 'message.committed',
              role: 'assistant',
              content: 'older',
            },
          ],
        }),
      };
    });
    vi.stubGlobal('fetch', fetchMock);

    const page = await listClassroomV2Messages('cth_page', {
      beforeSeq: 10,
      limit: 3,
    });
    expect(page.messages[0]?.content).toBe('older');
    expect(page.has_more).toBe(false);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
