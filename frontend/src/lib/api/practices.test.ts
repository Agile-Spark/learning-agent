import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  isTerminalRunStatus,
  practiceListResponseSchema,
  practiceResponseSchema,
  practiceRunResponseSchema,
  ruleVerdictPayloadSchema,
} from '@/lib/schemas/practices';

describe('practice schemas', () => {
  it('解析练习列表', () => {
    const parsed = practiceListResponseSchema.parse({
      items: [
        {
          id: 'prc_1',
          user_id: 'usr_1',
          title: 'Smoke run',
          language: 'python',
          latest_snapshot_id: 'snap_1',
          created_at: '2026-09-17T00:00:00Z',
        },
      ],
      next_cursor: null,
    });
    expect(parsed.items).toHaveLength(1);
    expect(parsed.items[0]?.title).toBe('Smoke run');
  });

  it('解析练习详情最小字段', () => {
    const parsed = practiceResponseSchema.parse({
      id: 'prc_1',
      user_id: 'usr_1',
      title: 'API call',
    });
    expect(parsed.latest_snapshot_id).toBeUndefined();
  });

  it('解析规则判定摘要', () => {
    const verdict = ruleVerdictPayloadSchema.parse({
      passed: false,
      reason_codes: ['TEST_FAILED'],
      failed_checks: [{ check_id: 't1', reason_code: 'TEST_FAILED' }],
    });
    expect(verdict.passed).toBe(false);
    expect(verdict.reason_codes).toContain('TEST_FAILED');
    expect(verdict.layer).toBe('can_do');
  });

  it('解析 run 响应且 mastery/skip 默认 false', () => {
    const run = practiceRunResponseSchema.parse({
      id: 'srun_1',
      practice_id: 'prc_1',
      status: 'succeeded',
      request_id: 'req_1',
      verdict: { passed: true, reason_codes: [] },
    });
    expect(run.mastery_updated).toBe(false);
    expect(run.skip_allowed).toBe(false);
    expect(isTerminalRunStatus(run.status)).toBe(true);
  });

  it('识别终态与进行中状态', () => {
    expect(isTerminalRunStatus('queued')).toBe(false);
    expect(isTerminalRunStatus('running')).toBe(false);
    expect(isTerminalRunStatus('succeeded')).toBe(true);
    expect(isTerminalRunStatus('failed')).toBe(true);
    expect(isTerminalRunStatus('timeout')).toBe(true);
    expect(isTerminalRunStatus('unknown')).toBe(true);
  });
});

describe('pollPracticeRunUntilTerminal', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('轮询至终态后返回', async () => {
    const { pollPracticeRunUntilTerminal } =
      await import('@/lib/api/practices');

    const responses = [
      {
        id: 'srun_1',
        practice_id: 'prc_1',
        status: 'running',
        request_id: 'req_1',
      },
      {
        id: 'srun_1',
        practice_id: 'prc_1',
        status: 'succeeded',
        request_id: 'req_1',
        verdict: { passed: true, reason_codes: [] },
        mastery_updated: false,
        skip_allowed: false,
      },
    ];
    let call = 0;

    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        const body = responses[Math.min(call, responses.length - 1)];
        call += 1;
        return {
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => body,
        };
      })
    );

    const result = await pollPracticeRunUntilTerminal('prc_1', 'srun_1', {
      intervalMs: 1,
      maxAttempts: 5,
    });
    expect(result.status).toBe('succeeded');
    expect(result.verdict?.passed).toBe(true);
    expect(call).toBeGreaterThanOrEqual(2);
  });
});
