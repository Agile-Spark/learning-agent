/**
 * Classroom v2 API — 对齐玄武 IMP-5d 短注。
 * 前缀：`/api/backend/classroom` → FastAPI `/api/v2/classroom`
 *
 * @see docs/initiatives/RELEASE-1.0/specs/玄武-RELEASE-1.0-切片4-IMP5d-API短注.md
 */
import {
  type ClassroomSseHandlers,
  parseClassroomSseData,
  readClassroomSseStream,
} from '@/lib/api/classroom';
import {
  apiFetch,
  type ApiFetchOptions,
  resolveApiUrl,
} from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import {
  type ClassroomV2AcceptRunRequest,
  type ClassroomV2AcceptRunResponse,
  classroomV2AcceptRunResponseSchema,
  type ClassroomV2Approval,
  classroomV2ApprovalSchema,
  type ClassroomV2CancelResponse,
  classroomV2CancelResponseSchema,
  type ClassroomV2CreateThreadRequest,
  type ClassroomV2JournalPage,
  classroomV2JournalPageSchema,
  type ClassroomV2MessagesPage,
  classroomV2MessagesPageSchema,
  type ClassroomV2RunResponse,
  classroomV2RunResponseSchema,
  type ClassroomV2Snapshot,
  classroomV2SnapshotSchema,
  type ClassroomV2ThreadMeta,
  classroomV2ThreadMetaSchema,
} from '@/lib/schemas/classroom-v2';

const BASE = '/api/backend/classroom';

export async function createClassroomV2Thread(
  body: ClassroomV2CreateThreadRequest,
  options: ApiFetchOptions = {}
): Promise<ClassroomV2ThreadMeta> {
  return apiFetch(`${BASE}/threads`, classroomV2ThreadMetaSchema, {
    ...options,
    method: 'POST',
    body,
  });
}

export async function getClassroomV2Thread(
  threadId: string,
  options: ApiFetchOptions = {}
): Promise<ClassroomV2ThreadMeta> {
  return apiFetch(
    `${BASE}/threads/${encodeURIComponent(threadId)}`,
    classroomV2ThreadMetaSchema,
    options
  );
}

/** GET .../snapshot — Session Store 权威 hydrate（can_send / active_run / last_seq / notices）. */
export async function getClassroomV2Snapshot(
  threadId: string,
  options: ApiFetchOptions = {}
): Promise<ClassroomV2Snapshot> {
  return apiFetch(
    `${BASE}/threads/${encodeURIComponent(threadId)}/snapshot`,
    classroomV2SnapshotSchema,
    options
  );
}

/** GET .../journal?after_seq=&limit= — REST 增量（SSE 伴侣）. */
export async function getClassroomV2Journal(
  threadId: string,
  options: ApiFetchOptions & { afterSeq?: number; limit?: number } = {}
): Promise<ClassroomV2JournalPage> {
  const { afterSeq = 0, limit, ...fetchOptions } = options;
  const params = new URLSearchParams();
  params.set('after_seq', String(afterSeq));
  if (limit != null) {
    params.set('limit', String(limit));
  }
  return apiFetch(
    `${BASE}/threads/${encodeURIComponent(threadId)}/journal?${params}`,
    classroomV2JournalPageSchema,
    fetchOptions
  );
}

/**
 * GET .../messages?before_seq=&limit= — 历史消息投影分页（IMP-18c／18d）.
 * `before_seq` 缺省由服务端取 event_head+1；传值则返回 seq < before_seq。
 * 读路径：不启模型、不 accept run。
 */
export async function listClassroomV2Messages(
  threadId: string,
  options: ApiFetchOptions & { beforeSeq?: number; limit?: number } = {}
): Promise<ClassroomV2MessagesPage> {
  const { beforeSeq, limit, ...fetchOptions } = options;
  const params = new URLSearchParams();
  if (beforeSeq != null) {
    params.set('before_seq', String(beforeSeq));
  }
  if (limit != null) {
    params.set('limit', String(limit));
  }
  const qs = params.toString();
  const path = `${BASE}/threads/${encodeURIComponent(threadId)}/messages${
    qs ? `?${qs}` : ''
  }`;
  return apiFetch(path, classroomV2MessagesPageSchema, fetchOptions);
}

export async function getClassroomV2Run(
  runId: string,
  options: ApiFetchOptions = {}
): Promise<ClassroomV2RunResponse> {
  return apiFetch(
    `${BASE}/runs/${encodeURIComponent(runId)}`,
    classroomV2RunResponseSchema,
    options
  );
}

export async function acceptClassroomV2Run(
  threadId: string,
  body: ClassroomV2AcceptRunRequest,
  options: ApiFetchOptions = {}
): Promise<ClassroomV2AcceptRunResponse> {
  return apiFetch(
    `${BASE}/threads/${encodeURIComponent(threadId)}/runs`,
    classroomV2AcceptRunResponseSchema,
    {
      ...options,
      method: 'POST',
      body,
    }
  );
}

/**
 * POST .../runs/{id}/cancel
 * - queued → may return status=cancelled
 * - inflight → cancel_requested（≠ 已停；IX-C2）
 */
export async function cancelClassroomV2Run(
  runId: string,
  options: ApiFetchOptions = {}
): Promise<ClassroomV2CancelResponse> {
  return apiFetch(
    `${BASE}/runs/${encodeURIComponent(runId)}/cancel`,
    classroomV2CancelResponseSchema,
    {
      ...options,
      method: 'POST',
      body: {},
    }
  );
}

export async function getClassroomV2Approval(
  runId: string,
  approvalId: string,
  options: ApiFetchOptions = {}
): Promise<ClassroomV2Approval> {
  return apiFetch(
    `${BASE}/runs/${encodeURIComponent(runId)}/approvals/${encodeURIComponent(approvalId)}`,
    classroomV2ApprovalSchema,
    options
  );
}

export async function decideClassroomV2Approval(
  runId: string,
  approvalId: string,
  body: { decision: 'approve' | 'reject'; expected_version: number },
  options: ApiFetchOptions = {}
): Promise<ClassroomV2Approval> {
  return apiFetch(
    `${BASE}/runs/${encodeURIComponent(runId)}/approvals/${encodeURIComponent(approvalId)}/decision`,
    classroomV2ApprovalSchema,
    { ...options, method: 'POST', body }
  );
}

/** Build v2 SSE URL with after_seq cursor (preferred over Last-Event-ID). */
export function classroomV2EventsUrl(
  threadId: string,
  afterSeq?: number | null
): string {
  const path = `${BASE}/threads/${encodeURIComponent(threadId)}/events`;
  const absolute = resolveApiUrl(path);
  if (afterSeq == null || afterSeq < 0) {
    return absolute;
  }
  const url = new URL(
    absolute,
    typeof window !== 'undefined' ? window.location.origin : 'http://localhost'
  );
  url.searchParams.set('after_seq', String(afterSeq));
  return url.toString();
}

/**
 * Subscribe to v2 SSE. Disconnect / abort only closes the stream — never cancels Run.
 */
export async function subscribeClassroomV2Events(
  threadId: string,
  afterSeq: number | null,
  handlers: ClassroomSseHandlers,
  signal?: AbortSignal
): Promise<void> {
  const response = await fetch(classroomV2EventsUrl(threadId, afterSeq), {
    method: 'GET',
    credentials: 'include',
    headers: { Accept: 'text/event-stream' },
    signal,
    cache: 'no-store',
  });

  if (!response.ok) {
    const error = new ApiError(`SSE HTTP ${response.status}`, {
      status: response.status,
      code: 'HTTP_ERROR',
    });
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

/** Re-export parse for tests / adapters. */
export { parseClassroomSseData };
