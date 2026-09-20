/**
 * Classroom API + SSE transport.
 *
 * SSE exception (MVP-5.1 / T-FE-3):
 * - Business REST uses `apiFetch` via TanStack Query hooks.
 * - Live classroom events use raw `fetch` in `subscribeClassroomEvents` only
 *   (credentials Cookie + Last-Event-ID). Do not scatter SSE `fetch` in pages.
 * - Lifecycle (connect / reconnect / abort) lives in `useClassroomSse`.
 */
import {
  apiFetch,
  type ApiFetchOptions,
  resolveApiUrl,
} from '@/lib/api/client';
import { apiStream, type StreamHandlers } from '@/lib/api/stream';
import {
  type ClassroomHelpResponse,
  classroomHelpResponseSchema,
  type ClassroomHistoryResponse,
  classroomHistoryResponseSchema,
  type ClassroomSseEnvelope,
  classroomSseEnvelopeSchema,
  type ClassroomThreadResponse,
  classroomThreadResponseSchema,
  type ClassroomTurnRequest,
  type ClassroomTurnResponse,
  classroomTurnResponseSchema,
} from '@/lib/schemas/classroom';

const BASE = '/api/backend';

export async function createClassroomThread(
  goalId: string,
  options: ApiFetchOptions = {}
): Promise<ClassroomThreadResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/classroom/thread`,
    classroomThreadResponseSchema,
    {
      ...options,
      method: 'POST',
    }
  );
}

export async function getClassroomThread(
  threadId: string,
  options: ApiFetchOptions = {}
): Promise<ClassroomThreadResponse> {
  return apiFetch(
    `${BASE}/classroom/threads/${encodeURIComponent(threadId)}`,
    classroomThreadResponseSchema,
    options
  );
}

export async function submitClassroomTurn(
  threadId: string,
  body: ClassroomTurnRequest,
  options: ApiFetchOptions & StreamHandlers = {}
): Promise<ClassroomTurnResponse> {
  return apiStream(
    `${BASE}/classroom/threads/${encodeURIComponent(threadId)}/turns`,
    classroomTurnResponseSchema,
    {
      ...options,
      method: 'POST',
      body,
    }
  );
}

export async function requestClassroomHelp(
  threadId: string,
  options: ApiFetchOptions = {}
): Promise<ClassroomHelpResponse> {
  return apiFetch(
    `${BASE}/classroom/threads/${encodeURIComponent(threadId)}/actions/help`,
    classroomHelpResponseSchema,
    {
      ...options,
      method: 'POST',
    }
  );
}

/** GET /classroom/threads/{id}/history — REST hydrate before SSE (N-03). */
export async function getClassroomHistory(
  threadId: string,
  options: ApiFetchOptions & {
    limit?: number;
    beforeSeq?: number;
  } = {}
): Promise<ClassroomHistoryResponse> {
  const { limit, beforeSeq, ...fetchOptions } = options;
  const params = new URLSearchParams();
  if (limit != null) {
    params.set('limit', String(limit));
  }
  if (beforeSeq != null) {
    params.set('before_seq', String(beforeSeq));
  }
  const qs = params.toString();
  const path = `${BASE}/classroom/threads/${encodeURIComponent(threadId)}/history${
    qs ? `?${qs}` : ''
  }`;
  return apiFetch(path, classroomHistoryResponseSchema, fetchOptions);
}

export type ClassroomSseHandlers = {
  onEvent: (event: ClassroomSseEnvelope) => void;
  onError?: (error: unknown) => void;
};

/**
 * Build classroom SSE URL with optional Last-Event-ID query (EventSource
 * cannot set custom headers; backend accepts Query).
 */
export function classroomEventsUrl(
  threadId: string,
  lastEventId?: string | null
): string {
  const path = `${BASE}/classroom/threads/${encodeURIComponent(threadId)}/events`;
  const absolute = resolveApiUrl(path);
  if (!lastEventId) {
    return absolute;
  }
  const url = new URL(
    absolute,
    typeof window !== 'undefined' ? window.location.origin : 'http://localhost'
  );
  url.searchParams.set('Last-Event-ID', lastEventId);
  return url.toString();
}

/** Parse one SSE data JSON line into a validated envelope (or null). */
export function parseClassroomSseData(
  raw: string
): ClassroomSseEnvelope | null {
  const trimmed = raw.trim();
  if (!trimmed) {
    return null;
  }
  try {
    const json: unknown = JSON.parse(trimmed);
    const parsed = classroomSseEnvelopeSchema.safeParse(json);
    return parsed.success ? parsed.data : null;
  } catch {
    return null;
  }
}

/**
 * Consume a text/event-stream body, invoking onEvent for each data frame.
 * Ignores comment heartbeats (`: ping`).
 */
export async function readClassroomSseStream(
  body: ReadableStream<Uint8Array>,
  handlers: ClassroomSseHandlers,
  signal?: AbortSignal
): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const abort = () => {
    void reader.cancel().catch(() => undefined);
  };
  signal?.addEventListener('abort', abort, { once: true });

  try {
    while (true) {
      if (signal?.aborted) {
        break;
      }
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() ?? '';
      for (const part of parts) {
        const event = parseSseBlock(part);
        if (event) {
          handlers.onEvent(event);
        }
      }
    }
  } catch (error) {
    if (signal?.aborted) {
      return;
    }
    handlers.onError?.(error);
    throw error;
  } finally {
    signal?.removeEventListener('abort', abort);
  }
}

function parseSseBlock(block: string): ClassroomSseEnvelope | null {
  const lines = block.split('\n');
  const dataLines: string[] = [];
  for (const line of lines) {
    if (line.startsWith(':')) {
      continue;
    }
    if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trimStart());
    }
  }
  if (dataLines.length === 0) {
    return null;
  }
  return parseClassroomSseData(dataLines.join('\n'));
}

/**
 * Subscribe to classroom SSE with Cookie credentials and Last-Event-ID query.
 * Reconnect is owned by the caller (pass updated lastEventId).
 */
export async function subscribeClassroomEvents(
  threadId: string,
  lastEventId: string | null,
  handlers: ClassroomSseHandlers,
  signal?: AbortSignal
): Promise<void> {
  const response = await fetch(classroomEventsUrl(threadId, lastEventId), {
    method: 'GET',
    credentials: 'include',
    headers: { Accept: 'text/event-stream' },
    signal,
    cache: 'no-store',
  });

  if (!response.ok) {
    const error = new Error(`SSE HTTP ${response.status}`);
    handlers.onError?.(error);
    throw error;
  }
  if (!response.body) {
    const error = new Error('SSE response missing body');
    handlers.onError?.(error);
    throw error;
  }

  await readClassroomSseStream(response.body, handlers, signal);
}
