import {
  type ClassroomSseEnvelope,
  classroomSseEnvelopeSchema,
} from '@/lib/schemas/classroom';

export type ClassroomSseHandlers = {
  onEvent: (event: ClassroomSseEnvelope) => void;
  onError?: (error: unknown) => void;
};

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
    while (!signal?.aborted) {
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
    reader.releaseLock();
  }
}

function parseSseBlock(block: string): ClassroomSseEnvelope | null {
  const dataLines = block
    .split('\n')
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).trimStart());
  return dataLines.length > 0
    ? parseClassroomSseData(dataLines.join('\n'))
    : null;
}
