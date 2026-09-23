import { afterEach, describe, expect, it, vi } from 'vitest';
import { listClassroomV2Messages } from '@/lib/api/classroom-v2';
import { classroomV2MessagesPageSchema } from '@/lib/schemas/classroom-v2';

describe('classroom v2 messages · IMP-18d', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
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
