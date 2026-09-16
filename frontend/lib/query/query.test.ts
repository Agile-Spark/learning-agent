import { describe, expect, it } from 'vitest';
import { resolveApiUrl } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import { queryKeys } from '@/lib/query/keys';
import { isUnauthenticated, shouldRetryQuery } from '@/lib/query/retry';

describe('resolveApiUrl (node / SSR)', () => {
  it('将 /api/backend 映射到 FastAPI /api/v1', () => {
    expect(resolveApiUrl('/api/backend/me')).toBe(
      'http://127.0.0.1:3001/api/v1/me'
    );
  });
});

describe('queryKeys', () => {
  it('me 相关 key 共享前缀便于失效', () => {
    expect(queryKeys.profile[0]).toBe('me');
    expect(queryKeys.points[0]).toBe('me');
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
