import type { z } from 'zod';
import { CSRF_HEADER, readCsrfToken } from '@/lib/api/csrf';
import { ApiError, mapFailedResponse } from '@/lib/api/errors';

const MUTATING = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);
const BACKEND_PREFIX = '/api/backend';
const BACKEND_V2_PREFIX = '/api/backend-v2';

export type ApiFetchOptions = {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  /** Skip CSRF header (e.g. first-party health). Default: attach on mutating verbs. */
  skipCsrf?: boolean;
  /** Skip Idempotency-Key on mutating verbs. */
  skipIdempotency?: boolean;
  headers?: HeadersInit;
  /** Forward Cookie on SSR prefetch (RSC → FastAPI). */
  cookie?: string;
};

function newIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID();
  }
  return `idem_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

/** Browser: Next rewrite. Server: FastAPI origin (App Router prefetch). */
export function resolveApiUrl(path: string): string {
  const normalized = path.startsWith('/') ? path : `${BACKEND_PREFIX}/${path}`;
  if (typeof window === 'undefined') {
    const origin = process.env.API_INTERNAL_URL || 'http://127.0.0.1:3001';
    if (normalized.startsWith(BACKEND_V2_PREFIX)) {
      return `${origin}/api/v2${normalized.slice(BACKEND_V2_PREFIX.length)}`;
    }
    const apiPath = normalized.startsWith(BACKEND_PREFIX)
      ? `/api/v1${normalized.slice(BACKEND_PREFIX.length)}`
      : normalized;
    return `${origin}${apiPath}`;
  }
  return normalized;
}

/**
 * Low-level request used by JSON and SSE clients.
 * Always sends credentials in the browser.
 */
export async function apiRequest(
  path: string,
  options: ApiFetchOptions & { accept?: string } = {}
): Promise<Response> {
  const method = (options.method ?? 'GET').toUpperCase();
  const headers = new Headers(options.headers);
  if (options.accept) {
    headers.set('Accept', options.accept);
  } else if (!headers.has('Accept')) {
    headers.set('Accept', 'application/json');
  }
  if (options.cookie && !headers.has('Cookie')) {
    headers.set('Cookie', options.cookie);
  }

  const isMutating = MUTATING.has(method);
  if (isMutating && !options.skipCsrf) {
    const csrf = readCsrfToken();
    if (csrf) {
      headers.set(CSRF_HEADER, csrf);
    }
  }
  if (
    isMutating &&
    !options.skipIdempotency &&
    !headers.has('Idempotency-Key')
  ) {
    headers.set('Idempotency-Key', newIdempotencyKey());
  }

  let body: BodyInit | undefined;
  if (options.body !== undefined) {
    headers.set('Content-Type', 'application/json');
    body = JSON.stringify(options.body);
  }

  return fetch(resolveApiUrl(path), {
    method,
    headers,
    body,
    signal: options.signal,
    credentials: 'include',
    cache: 'no-store',
  });
}

/**
 * Low-level JSON client used by TanStack Query `queryFn` / `mutationFn`.
 * Always sends credentials in the browser; validates success body with Zod.
 */
export async function apiFetch<T>(
  path: string,
  schema: z.ZodType<T>,
  options: ApiFetchOptions = {}
): Promise<T> {
  const response = await apiRequest(path, options);

  if (response.status === 204) {
    return schema.parse(undefined);
  }

  if (!response.ok) {
    throw await mapFailedResponse(response);
  }

  const contentType = response.headers.get('content-type') ?? '';
  if (!contentType.includes('application/json')) {
    throw new ApiError('Unexpected non-JSON response', {
      status: response.status,
      code: 'HTTP_ERROR',
    });
  }

  const json: unknown = await response.json();
  return schema.parse(json);
}
