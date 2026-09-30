import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  getGoalDetail,
  getGoalLearningRecords,
  listGoals,
  saveGoalSelfCheck,
} from '@/lib/api/goals';
import { goalDetailResponseSchema } from '@/lib/schemas/goals';

const detail = {
  goal: {
    id: 'goal_1',
    status: 'active',
    goal_phase: 'studying',
    course_version_id: 'personal:goal_1:1',
  },
  syllabus: {
    schema_version: 'SyllabusDraftV1',
    goal: '学习 Python',
    title: 'Python',
    version: 1,
    nodes: [
      {
        node_id: 'n1',
        order: 1,
        title: '函数',
        description: '理解函数',
        suggested_learning_time: 20,
        difficulty: 'easy',
        knowledge_points: [{ name: '参数', description: '输入值' }],
        lesson_script: '课堂稿',
      },
    ],
    completion_project: '小项目',
  },
  confirmation_summary: '已确认学习大纲',
  generation_status: 'locked',
  progress: { done: 0, total: 1, percent: 0 },
  project: { passed: false, status: 'not_started' },
  self_check: {
    version: null,
    status: 'not_generated',
    items: [],
    all_submitted: false,
  },
  learning_records: {
    items: [
      {
        record_id: 'r1',
        event_id: 'r1',
        occurred_at: '2026-09-30T00:00:00Z',
        node_id: 'n1',
        event_type: 'answer',
        summary: '回答',
        feedback: { status: 'pending' },
      },
    ],
    next_cursor: 'r1',
  },
  next_step: '继续学习',
  readonly_reason: null,
};
const response = (body: unknown) =>
  new Response(JSON.stringify(body), {
    headers: { 'content-type': 'application/json' },
  });

describe('MVP-5.9 goal contracts', () => {
  afterEach(() => vi.unstubAllGlobals());
  it('keeps syllabus metadata and independent record feedback from the detail DTO', () => {
    const parsed = goalDetailResponseSchema.parse(detail);
    expect(parsed.syllabus?.nodes[0]?.knowledge_points?.[0]).toEqual({
      name: '参数',
      description: '输入值',
    });
    expect(parsed.syllabus?.schema_version).toBe('SyllabusDraftV1');
    expect(parsed.self_check.version).toBeNull();
    expect(parsed.learning_records.items[0]?.feedback?.status).toBe('pending');
  });
  it('sends public phase, sort and opaque list cursor without changing their values', async () => {
    const fetch = vi.fn(async (_url: string, _options?: RequestInit) =>
      response({ items: [], next_cursor: null })
    );
    vi.stubGlobal('fetch', fetch);
    await listGoals({
      status: 'deleted',
      sort: 'progress',
      cursor: 'signed+/cursor',
      limit: 20,
    });
    const url = new URL(String(fetch.mock.calls[0]?.[0]));
    expect(url.searchParams.get('status')).toBe('deleted');
    expect(url.searchParams.get('sort')).toBe('progress');
    expect(url.searchParams.get('cursor')).toBe('signed+/cursor');
  });
  it('uses the server record cursor for detail and subsequent record pages', async () => {
    const fetch = vi.fn(async (url: string) =>
      response(
        url.includes('learning-records') ? detail.learning_records : detail
      )
    );
    vi.stubGlobal('fetch', fetch);
    await getGoalDetail('goal_1', { cursor: 'r1' });
    await getGoalLearningRecords('goal_1', 'r1');
    expect(
      new URL(String(fetch.mock.calls[0]?.[0])).searchParams.get(
        'before_record_id'
      )
    ).toBe('r1');
    expect(new URL(String(fetch.mock.calls[1]?.[0])).pathname).toBe(
      '/api/v2/goals/goal_1/learning-records'
    );
  });
  it('submits self-check selections with the frozen version and validates the self-check response', async () => {
    const fetch = vi.fn(async (_url: string, _options?: RequestInit) =>
      response({
        version: 1,
        status: 'ready',
        items: [{ id: 'c1', text: '可解释', checked: true, submitted: true }],
        all_submitted: true,
      })
    );
    vi.stubGlobal('fetch', fetch);
    const result = await saveGoalSelfCheck('goal_1', 1, ['c1'], true);
    const init = fetch.mock.calls[0]?.[1] as RequestInit;
    expect(JSON.parse(String(init.body))).toEqual({
      expected_version: 1,
      checked_item_ids: ['c1'],
      submit: true,
    });
    expect(result.all_submitted).toBe(true);
  });
});
