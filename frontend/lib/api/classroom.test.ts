import { describe, expect, it } from 'vitest';
import { classroomEventsUrl, parseClassroomSseData } from '@/lib/api/classroom';

describe('classroom SSE helpers', () => {
  it('classroomEventsUrl 附带 Last-Event-ID query', () => {
    const url = classroomEventsUrl('thr_1', 'evt_9');
    expect(url).toContain('/classroom/threads/thr_1/events');
    expect(url).toContain('Last-Event-ID=evt_9');
  });

  it('parseClassroomSseData 校验 envelope', () => {
    const parsed = parseClassroomSseData(
      JSON.stringify({
        event_id: 'evt_1',
        thread_id: 'thr_1',
        type: 'snapshot_hint',
        data: { reason: 'calibrate_with_rest_snapshot' },
      })
    );
    expect(parsed?.type).toBe('snapshot_hint');
    expect(parseClassroomSseData('not-json')).toBeNull();
  });
});
