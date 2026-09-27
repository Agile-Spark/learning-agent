import { afterEach, describe, expect, it, vi } from 'vitest';
import { postEmailCode } from '@/lib/api/auth';
import { getGoal } from '@/lib/api/goals';
import { getMe, postProfileChatTurn } from '@/lib/api/me';
import { getPractice } from '@/lib/api/practices';
import { getGoalProject } from '@/lib/api/project';
import { checkHealth } from '@/lib/health';

describe('non-classroom v2 routing', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('routes JSON, stream, SSR and health requests through v2', async () => {
    const requests: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        requests.push(String(input));
        return new Response(
          JSON.stringify({ error: { code: 'UNAUTHENTICATED' } }),
          {
            status: 401,
            headers: { 'content-type': 'application/json' },
          }
        );
      })
    );

    const calls = [
      postEmailCode({ email: 'reader@example.com', scene: 'login' }),
      getMe({ cookie: 'la_session=test' }),
      postProfileChatTurn('hello'),
      getGoal('goal 1'),
      getPractice('practice 1'),
      getGoalProject('goal 1'),
      checkHealth(),
    ];
    const results = await Promise.allSettled(calls);

    expect(results.every((result) => result.status === 'rejected')).toBe(true);
    expect(requests).toEqual([
      'http://127.0.0.1:3001/api/v2/auth/email-codes',
      'http://127.0.0.1:3001/api/v2/me',
      'http://127.0.0.1:3001/api/v2/me/profile/chat/turns',
      'http://127.0.0.1:3001/api/v2/goals/goal%201',
      'http://127.0.0.1:3001/api/v2/practices/practice%201',
      'http://127.0.0.1:3001/api/v2/goals/goal%201/project',
      'http://127.0.0.1:3001/api/v2/health/live',
    ]);
  });
});
