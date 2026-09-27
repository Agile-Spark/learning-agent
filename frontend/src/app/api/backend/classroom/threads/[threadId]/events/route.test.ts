import { afterEach, describe, expect, it, vi } from 'vitest';
import { GET } from './route';

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('classroom SSE route', () => {
  it('forwards the session and streams upstream events', async () => {
    let upstreamUrl: URL | null = null;
    let upstreamHeaders: Headers | undefined;
    vi.stubGlobal('fetch', async (url: URL, options: RequestInit) => {
      upstreamUrl = url;
      upstreamHeaders = options.headers as Headers;
      return new Response('data: {"type":"snapshot_hint"}\n\n', {
        headers: { 'content-type': 'text/event-stream' },
      });
    });

    const response = await GET(
      new Request(
        'http://localhost:3000/api/backend/classroom/threads/cth_1/events?after_seq=7',
        { headers: { cookie: 'la_session=test-session' } }
      ),
      { params: Promise.resolve({ threadId: 'cth_1' }) }
    );

    expect(upstreamUrl).not.toBeNull();
    expect(upstreamUrl!.pathname).toBe(
      '/api/v2/classroom/threads/cth_1/events'
    );
    expect(upstreamUrl!.searchParams.get('after_seq')).toBe('7');
    expect(upstreamHeaders?.get('cookie')).toBe('la_session=test-session');
    expect(response.headers.get('content-type')).toBe('text/event-stream');
    expect(await response.text()).toBe('data: {"type":"snapshot_hint"}\n\n');
  });
});
