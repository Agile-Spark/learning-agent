import { apiFetch, type ApiFetchOptions } from '@/lib/api/client';
import {
  isTerminalRunStatus,
  type Practice,
  type PracticeCodePutRequest,
  type PracticeCodeSnapshot,
  practiceCodeSnapshotResponseSchema,
  type PracticeCreateRequest,
  type PracticeListResponse,
  practiceListResponseSchema,
  practiceResponseSchema,
  type PracticeRun,
  type PracticeRunRequest,
  practiceRunResponseSchema,
  type PracticeSnapshotListResponse,
  practiceSnapshotListResponseSchema,
} from '@/lib/schemas/practices';

const BASE = '/api/backend';

export type ListPracticesParams = {
  limit?: number;
  cursor?: string | null;
};

export async function listMyPractices(
  params: ListPracticesParams = {},
  options: ApiFetchOptions = {}
): Promise<PracticeListResponse> {
  const search = new URLSearchParams();
  if (params.limit != null) {
    search.set('limit', String(params.limit));
  }
  if (params.cursor) {
    search.set('cursor', params.cursor);
  }
  const qs = search.toString();
  const path = qs ? `${BASE}/me/practices?${qs}` : `${BASE}/me/practices`;
  return apiFetch(path, practiceListResponseSchema, options);
}

export async function createPractice(
  body: PracticeCreateRequest,
  options: ApiFetchOptions = {}
): Promise<Practice> {
  return apiFetch(`${BASE}/practices`, practiceResponseSchema, {
    ...options,
    method: 'POST',
    body,
  });
}

export async function getPractice(
  practiceId: string,
  options: ApiFetchOptions = {}
): Promise<Practice> {
  return apiFetch(
    `${BASE}/practices/${encodeURIComponent(practiceId)}`,
    practiceResponseSchema,
    options
  );
}

export async function listPracticeSnapshots(
  practiceId: string,
  options: ApiFetchOptions = {}
): Promise<PracticeSnapshotListResponse> {
  return apiFetch(
    `${BASE}/practices/${encodeURIComponent(practiceId)}/snapshots`,
    practiceSnapshotListResponseSchema,
    options
  );
}

export async function putPracticeCode(
  practiceId: string,
  body: PracticeCodePutRequest,
  options: ApiFetchOptions = {}
): Promise<PracticeCodeSnapshot> {
  return apiFetch(
    `${BASE}/practices/${encodeURIComponent(practiceId)}/code`,
    practiceCodeSnapshotResponseSchema,
    {
      ...options,
      method: 'PUT',
      body,
    }
  );
}

export async function submitPracticeRun(
  practiceId: string,
  body: PracticeRunRequest = {},
  options: ApiFetchOptions = {}
): Promise<PracticeRun> {
  return apiFetch(
    `${BASE}/practices/${encodeURIComponent(practiceId)}/runs`,
    practiceRunResponseSchema,
    {
      ...options,
      method: 'POST',
      body,
    }
  );
}

export async function getPracticeRun(
  practiceId: string,
  runId: string,
  options: ApiFetchOptions = {}
): Promise<PracticeRun> {
  return apiFetch(
    `${BASE}/practices/${encodeURIComponent(practiceId)}/runs/${encodeURIComponent(runId)}`,
    practiceRunResponseSchema,
    options
  );
}

export type PollPracticeRunOptions = ApiFetchOptions & {
  /** Poll interval in ms. Default 400. */
  intervalMs?: number;
  /** Max polls before giving up. Default 40. */
  maxAttempts?: number;
};

/**
 * Poll GET .../runs/{run_id} until terminal status or max attempts.
 * Used after POST .../runs returns 202.
 */
export async function pollPracticeRunUntilTerminal(
  practiceId: string,
  runId: string,
  options: PollPracticeRunOptions = {}
): Promise<PracticeRun> {
  const intervalMs = options.intervalMs ?? 400;
  const maxAttempts = options.maxAttempts ?? 40;
  let last: PracticeRun | null = null;

  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    last = await getPracticeRun(practiceId, runId, options);
    if (isTerminalRunStatus(last.status)) {
      return last;
    }
    await sleep(intervalMs, options.signal);
  }

  if (last) {
    return last;
  }
  throw new Error('Practice run poll exhausted without response');
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason ?? new DOMException('Aborted', 'AbortError'));
      return;
    }
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(timer);
        reject(signal.reason ?? new DOMException('Aborted', 'AbortError'));
      },
      { once: true }
    );
  });
}
