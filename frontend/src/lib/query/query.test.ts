import { describe, expect, it } from 'vitest';
import { resolveApiUrl } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import { queryKeys } from '@/lib/query/keys';
import { isUnauthenticated, shouldRetryQuery } from '@/lib/query/retry';

describe('resolveApiUrl (node / SSR)', () => {
  it('将 /api/backend 映射到 FastAPI /api/v2', () => {
    expect(resolveApiUrl('/api/backend/me')).toBe(
      'http://127.0.0.1:3001/api/v2/me'
    );
  });

  it('将课堂请求映射到同一 v2 入口', () => {
    expect(resolveApiUrl('/api/backend/classroom/threads/t1/snapshot')).toBe(
      'http://127.0.0.1:3001/api/v2/classroom/threads/t1/snapshot'
    );
  });

  it('旧双前缀不会误映射到新入口', () => {
    expect(resolveApiUrl('/api/backend-v2/classroom/threads')).toBe(
      'http://127.0.0.1:3001/api/backend-v2/classroom/threads'
    );
  });
});

describe('queryKeys', () => {
  it('me 相关 key 共享前缀便于失效', () => {
    expect(queryKeys.profile[0]).toBe('me');
    expect(queryKeys.points[0]).toBe('me');
    expect(queryKeys.badges[0]).toBe('me');
    expect(queryKeys.badges).toEqual(['me', 'badges']);
  });

  it('goal 相关 key 按 goalId 隔离', () => {
    expect(queryKeys.goal('goal_1')).toEqual(['goals', 'goal_1']);
    expect(queryKeys.diagnostic('goal_1')[2]).toBe('diagnostic');
    expect(queryKeys.plan('goal_1')[2]).toBe('plan');
    expect(queryKeys.project('goal_1')).toEqual(['goals', 'goal_1', 'project']);
    expect(queryKeys.classroomBootstrap('goal_1')).toEqual([
      'classroom',
      'bootstrap',
      'goal_1',
    ]);
    expect(queryKeys.classroomThread('thr_1')).toEqual([
      'classroom',
      'thread',
      'thr_1',
    ]);
  });

  it('practice 相关 key 按 practiceId 隔离', () => {
    expect(queryKeys.practices).toEqual(['practices']);
    expect(queryKeys.practice('prc_1')).toEqual(['practices', 'prc_1']);
    expect(queryKeys.practiceSnapshots('prc_1')).toEqual([
      'practices',
      'prc_1',
      'snapshots',
    ]);
    expect(queryKeys.practiceRun('prc_1', 'srun_1')).toEqual([
      'practices',
      'prc_1',
      'runs',
      'srun_1',
    ]);
  });
});

describe('shouldRetryQuery', () => {
  it('401/403 不重试', () => {
    const unauth = new ApiError('no', { status: 401, code: 'UNAUTHENTICATED' });
    expect(shouldRetryQuery(0, unauth)).toBe(false);
    expect(isUnauthenticated(unauth)).toBe(true);
  });

  it('其它错误最多重试两次', () => {
    expect(shouldRetryQuery(0, new Error('net'))).toBe(true);
    expect(shouldRetryQuery(2, new Error('net'))).toBe(false);
  });
});
