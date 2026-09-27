import { describe, expect, it } from 'vitest';
import { healthSchema } from '@/lib/health';

describe('healthSchema', () => {
  it('接受 status=ok', () => {
    expect(healthSchema.parse({ status: 'ok' })).toEqual({ status: 'ok' });
  });

  it('拒绝非 ok 状态', () => {
    expect(() => healthSchema.parse({ status: 'down' })).toThrow();
  });
});
