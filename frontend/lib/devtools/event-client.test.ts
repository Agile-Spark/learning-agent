import { describe, expect, it } from 'vitest';
import { learningAgentDevtools } from '@/lib/devtools/event-client';

describe('learningAgentDevtools EventClient', () => {
  it('delivers typed runtime-action payloads via the internal target', () => {
    const seen: Array<{ action: string; at: string }> = [];
    // withEventTarget keeps delivery in-process without the Vite/client bus
    // (needed in Node/Vitest where TanStackDevtools is not mounted).
    const off = learningAgentDevtools.on(
      'runtime-action',
      (event) => {
        seen.push(event.payload);
      },
      { withEventTarget: true }
    );

    learningAgentDevtools.emit('runtime-action', {
      action: 'dev-login',
      at: '2026-09-16T00:00:00.000Z',
    });

    expect(seen).toEqual([
      { action: 'dev-login', at: '2026-09-16T00:00:00.000Z' },
    ]);
    off();
  });
});
