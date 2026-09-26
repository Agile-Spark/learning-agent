export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const apiInternalUrl = process.env.API_INTERNAL_URL || 'http://127.0.0.1:3001';

export async function GET(
  request: Request,
  context: { params: Promise<{ threadId: string }> }
): Promise<Response> {
  const { threadId } = await context.params;
  const upstreamUrl = new URL(
    `/api/v2/classroom/threads/${encodeURIComponent(threadId)}/events`,
    apiInternalUrl
  );
  const cursor = new URL(request.url).searchParams.get('after_seq');
  if (cursor !== null) {
    upstreamUrl.searchParams.set('after_seq', cursor);
  }
  const headers = new Headers({ Accept: 'text/event-stream' });
  const cookie = request.headers.get('cookie');
  if (cookie) {
    headers.set('cookie', cookie);
  }
  const lastEventId = request.headers.get('last-event-id');
  if (lastEventId) {
    headers.set('last-event-id', lastEventId);
  }

  try {
    const upstream = await fetch(upstreamUrl, {
      headers,
      cache: 'no-store',
      signal: request.signal,
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        'Content-Type':
          upstream.headers.get('content-type') ?? 'text/event-stream',
        'Cache-Control': 'no-cache, no-transform',
        'X-Accel-Buffering': 'no',
      },
    });
  } catch {
    return Response.json(
      { error: { code: 'SSE_UPSTREAM_UNAVAILABLE' } },
      { status: 502 }
    );
  }
}
