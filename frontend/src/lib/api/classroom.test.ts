import { describe, expect, it } from 'vitest';
import { parseClassroomSseData } from '@/lib/api/classroom';
import { classroomV2EventsUrl } from '@/lib/api/classroom-v2';

describe('classroom SSE helpers', () => {
  it('classroomV2EventsUrl 附带 after_seq 游标', () => {
    const url = classroomV2EventsUrl('thr_1', 9);
    expect(url).toContain('/classroom/threads/thr_1/events');
    expect(url).toContain('after_seq=9');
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
