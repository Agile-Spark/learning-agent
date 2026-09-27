import type { z } from 'zod';
import { type ApiFetchOptions, apiRequest } from '@/lib/api/client';
import { ApiError, mapFailedResponse } from '@/lib/api/errors';

export type SyllabusStreamNode = {
  node_id: string;
  order: number;
  title: string;
  lesson_script: string;
};

/** Visible text accumulated for one in-flight model turn. Not persisted. */
export type StreamFields = {
  text: string;
  title: string;
  nodes: SyllabusStreamNode[];
  completion_project: string;
  assistant_message: string;
  summary: string;
  question: string;
};

export type StreamHandlers = {
  onVisible?: (fields: StreamFields) => void;
};

const SNAPSHOT_EVENTS = new Set(['snapshot', 'done', 'committed']);
const ERROR_EVENTS = new Set(['error', 'failed']);

export function createStreamFields(): StreamFields {
  return {
    text: '',
    title: '',
    nodes: [],
    completion_project: '',
    assistant_message: '',
    summary: '',
    question: '',
  };
}

function mergeText(prev: string, next: string): string {
  if (!next) {
    return prev;
  }
  if (!prev || next.startsWith(prev)) {
    return next;
  }
  if (prev.startsWith(next)) {
    return prev;
  }
  return prev + next;
}

function asNode(value: unknown, index: number): SyllabusStreamNode | null {
  if (!value || typeof value !== 'object') {
    return null;
  }
  const raw = value as Record<string, unknown>;
  const nodeId =
    typeof raw.node_id === 'string' && raw.node_id.trim()
      ? raw.node_id
      : `n${index + 1}`;
  const order = typeof raw.order === 'number' ? raw.order : index + 1;
  return {
    node_id: nodeId,
    order,
    title: typeof raw.title === 'string' ? raw.title : '',
    lesson_script:
      typeof raw.lesson_script === 'string' ? raw.lesson_script : '',
  };
}

function mergeNodes(
  prev: SyllabusStreamNode[],
  incoming: unknown
): SyllabusStreamNode[] {
  if (!Array.isArray(incoming)) {
    return prev;
  }
  const map = new Map(prev.map((node) => [node.node_id, { ...node }]));
  incoming.forEach((item, index) => {
    const node = asNode(item, index);
    if (!node) {
      return;
    }
    const old = map.get(node.node_id);
    if (!old) {
      map.set(node.node_id, node);
      return;
    }
    map.set(node.node_id, {
      ...old,
      order: node.order || old.order,
      title: mergeText(old.title, node.title),
      lesson_script: mergeText(old.lesson_script, node.lesson_script),
    });
  });
  return [...map.values()].sort((a, b) => a.order - b.order);
}

/** Apply one visible delta. Keys such as `decision` are ignored. */
export function applyStreamData(
  state: StreamFields,
  data: unknown
): StreamFields {
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    return state;
  }
  const record = data as Record<string, unknown>;
  if (typeof record.field === 'string' && typeof record.text === 'string') {
    return applyNamedField(state, record.field, record.text);
  }
  const next: StreamFields = {
    ...state,
    nodes: state.nodes.map((node) => ({ ...node })),
  };
  if (typeof record.text === 'string') {
    next.text = mergeText(next.text, record.text);
  }
  if (typeof record.delta === 'string') {
    next.text = mergeText(next.text, record.delta);
  }
  if (typeof record.summary === 'string') {
    next.summary = mergeText(next.summary, record.summary);
  }
  if (typeof record.question === 'string') {
    next.question = mergeText(next.question, record.question);
  }
  if (typeof record.stem === 'string') {
    next.question = mergeText(next.question, record.stem);
  }
  if (typeof record.assistant_message === 'string') {
    next.assistant_message = mergeText(
      next.assistant_message,
      record.assistant_message
    );
  }
  if (typeof record.title === 'string') {
    next.title = mergeText(next.title, record.title);
  }
  if (typeof record.completion_project === 'string') {
    next.completion_project = mergeText(
      next.completion_project,
      record.completion_project
    );
  }
  if ('nodes' in record) {
    next.nodes = mergeNodes(next.nodes, record.nodes);
  }
  return next;
}

function applyNamedField(
  state: StreamFields,
  field: string,
  text: string
): StreamFields {
  if (!text || field === 'decision' || field === 'debug_context') {
    return state;
  }
  const next: StreamFields = {
    ...state,
    nodes: state.nodes.map((node) => ({ ...node })),
  };
  if (field === 'text' || field === 'delta') {
    next.text = mergeText(next.text, text);
    return next;
  }
  if (field === 'summary') {
    next.summary = mergeText(next.summary, text);
    return next;
  }
  if (field === 'question' || field === 'stem') {
    next.question = mergeText(next.question, text);
    return next;
  }
  if (field === 'assistant_message') {
    next.assistant_message = mergeText(next.assistant_message, text);
    return next;
  }
  if (field === 'title') {
    next.title = mergeText(next.title, text);
    return next;
  }
  if (field === 'completion_project') {
    next.completion_project = mergeText(next.completion_project, text);
    return next;
  }
  if (field === 'section_title') {
    const last = next.nodes.at(-1);
    if (last && !last.lesson_script) {
      last.title = mergeText(last.title, text);
    } else {
      next.nodes.push({
        node_id: `live-${next.nodes.length}`,
        order: next.nodes.length + 1,
        title: text,
        lesson_script: '',
      });
    }
    return next;
  }
  if (field === 'lesson_script') {
    const last = next.nodes.at(-1);
    if (last) {
      last.lesson_script = mergeText(last.lesson_script, text);
    } else {
      next.text = mergeText(next.text, text);
    }
    return next;
  }
  return state;
}

export type SseReduction = {
  fields: StreamFields;
  snapshot: unknown | null;
  error: { code: string; message: string } | null;
};

function hasVisible(fields: StreamFields): boolean {
  return Boolean(
    fields.text ||
    fields.title ||
    fields.nodes.length ||
    fields.completion_project ||
    fields.assistant_message ||
    fields.summary ||
    fields.question
  );
}

function asRecord(data: unknown): Record<string, unknown> | null {
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    return null;
  }
  return data as Record<string, unknown>;
}

/**
 * Reduce a complete SSE document (tests and the response reader).
 * Event names: `delta` (visible), `error` (failure), `snapshot`/`done`/`committed`.
 */
export function reduceSseDocument(source: string): SseReduction {
  return reduceSseBlocks(createStreamFields(), source);
}

function reduceSseBlocks(start: StreamFields, source: string): SseReduction {
  let fields = start;
  let snapshot: unknown | null = null;
  let error: { code: string; message: string } | null = null;
  const blocks = source.split('\n\n');
  for (const block of blocks) {
    if (error || snapshot) {
      break;
    }
    const parsed = parseSseBlock(block);
    if (!parsed) {
      continue;
    }
    const record = asRecord(parsed.data);
    const named =
      parsed.event || (typeof record?.type === 'string' ? record.type : '');
    if (ERROR_EVENTS.has(named)) {
      error = {
        code:
          typeof record?.code === 'string'
            ? record.code
            : 'UPSTREAM_MODEL_ERROR',
        message: typeof record?.message === 'string' ? record.message : '',
      };
      break;
    }
    if (SNAPSHOT_EVENTS.has(named)) {
      snapshot = record && 'snapshot' in record ? record.snapshot : parsed.data;
      break;
    }
    fields = applyStreamData(fields, parsed.data);
  }
  return { fields, snapshot, error };
}

function parseSseBlock(block: string): { event: string; data: unknown } | null {
  const lines = block.split('\n');
  let event = '';
  const dataLines: string[] = [];
  for (const line of lines) {
    if (!line || line.startsWith(':')) {
      continue;
    }
    if (line.startsWith('event:')) {
      event = line.slice(6).trim();
      continue;
    }
    if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trimStart());
    }
  }
  if (dataLines.length === 0) {
    return null;
  }
  const raw = dataLines.join('\n');
  try {
    return { event, data: JSON.parse(raw) as unknown };
  } catch {
    return { event, data: { text: raw } };
  }
}

async function readSse(
  body: ReadableStream<Uint8Array>,
  onVisible: ((fields: StreamFields) => void) | undefined,
  signal?: AbortSignal
): Promise<unknown> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let fields = createStreamFields();
  let snapshot: unknown | null = null;

  const abort = () => {
    void reader.cancel().catch(() => undefined);
  };
  signal?.addEventListener('abort', abort, { once: true });

  try {
    while (!snapshot) {
      if (signal?.aborted) {
        throw new DOMException('Aborted', 'AbortError');
      }
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() ?? '';
      for (const part of parts) {
        const step = reduceSseBlocks(fields, part);
        const grew = hasVisible(step.fields) && step.fields !== fields;
        fields = step.fields;
        if (grew || hasVisible(step.fields)) {
          onVisible?.(fields);
          if (onVisible) {
            await new Promise<void>((resolve) => {
              setTimeout(resolve, 0);
            });
          }
        }
        if (step.error) {
          throw new ApiError(step.error.message || 'stream error', {
            status: 502,
            code: step.error.code,
          });
        }
        if (step.snapshot !== null) {
          snapshot = step.snapshot;
          break;
        }
      }
    }
  } finally {
    signal?.removeEventListener('abort', abort);
  }

  if (snapshot === null) {
    throw new ApiError('Stream ended without a saved snapshot', {
      status: 502,
      code: 'UPSTREAM_MODEL_ERROR',
    });
  }
  return snapshot;
}

/**
 * POST that prefers `text/event-stream` and falls back to JSON.
 * JSON responses resolve only after the full body (no incremental paint).
 */
export async function apiStream<T>(
  path: string,
  schema: z.ZodType<T>,
  options: ApiFetchOptions & StreamHandlers = {}
): Promise<T> {
  const { onVisible, ...request } = options;
  const response = await apiRequest(path, {
    ...request,
    accept: 'text/event-stream, application/json',
  });

  if (!response.ok) {
    throw await mapFailedResponse(response);
  }

  const contentType = response.headers.get('content-type') ?? '';
  if (!contentType.includes('text/event-stream')) {
    if (response.status === 204) {
      return schema.parse(undefined);
    }
    const json: unknown = await response.json();
    return schema.parse(json);
  }

  if (!response.body) {
    throw new ApiError('Stream response missing body', {
      status: response.status,
      code: 'HTTP_ERROR',
    });
  }

  const snapshot = await readSse(response.body, onVisible, options.signal);
  return schema.parse(snapshot);
}
