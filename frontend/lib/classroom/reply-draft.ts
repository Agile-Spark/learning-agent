import type { ClassroomSseEnvelope } from '@/lib/schemas/classroom';
import type { ClassroomV2Snapshot } from '@/lib/schemas/classroom-v2';

export function splitGraphemes(text: string): string[] {
  if (typeof Intl.Segmenter !== 'function') {
    return Array.from(text);
  }
  return Array.from(
    new Intl.Segmenter(undefined, { granularity: 'grapheme' }).segment(text),
    (part) => part.segment
  );
}

export type ReplyDraft = {
  runId: string;
  messageId: string;
  attemptNo: number;
  text: string;
  seq: number;
  completed?: boolean;
  revealed?: boolean;
};

export function draftFromSnapshot(
  previous: ReplyDraft | null,
  snapshot: ClassroomV2Snapshot
): ReplyDraft | null {
  if (previous && snapshot.last_seq < previous.seq) {
    return previous;
  }
  if (!snapshot.active_run) {
    if (!previous) {
      return null;
    }
    const committed = snapshot.messages.find(
      (message) =>
        message.type === 'message.committed' &&
        message.run_id === previous.runId &&
        typeof message.content === 'string'
    );
    if (committed) {
      return {
        ...previous,
        text: committed.content as string,
        seq: snapshot.last_seq,
        completed: true,
      };
    }
    return null;
  }
  const data = snapshot.draft;
  if (
    !data ||
    typeof data.run_id !== 'string' ||
    typeof data.message_id !== 'string' ||
    typeof data.attempt_no !== 'number' ||
    typeof data.text !== 'string' ||
    data.run_id !== snapshot.active_run.run_id ||
    data.attempt_no !== snapshot.active_run.attempt_no
  ) {
    return null;
  }
  if (previous?.completed && previous.runId === data.run_id) {
    return previous;
  }
  return {
    runId: data.run_id,
    messageId: data.message_id,
    attemptNo: data.attempt_no,
    text: data.text,
    seq: snapshot.last_seq,
  };
}

export function applyDraftEvent(
  previous: ReplyDraft | null,
  event: ClassroomSseEnvelope
): ReplyDraft | null {
  if (
    typeof event.seq !== 'number' ||
    (previous && event.seq <= previous.seq)
  ) {
    return previous;
  }
  const runId = event.run_id ?? event.data.run_id;
  if (typeof runId !== 'string') {
    return previous;
  }
  if (event.type === 'run.completed' && previous?.runId === runId) {
    const finalText = event.data.message;
    if (typeof finalText !== 'string') {
      return null;
    }
    return {
      ...previous,
      text: finalText,
      seq: event.seq,
      completed: true,
    };
  }
  if (
    event.type === 'run.failed' ||
    event.type === 'run.cancelled' ||
    event.type === 'message.aborted'
  ) {
    return previous?.runId === runId ? null : previous;
  }
  const messageId = event.data.message_id;
  const attemptNo = event.data.attempt_no;
  if (typeof messageId !== 'string' || typeof attemptNo !== 'number') {
    return previous;
  }
  if (
    event.type === 'message.started' ||
    event.type === 'message.draft.reset'
  ) {
    return { runId, messageId, attemptNo, text: '', seq: event.seq };
  }
  if (event.type !== 'message.part.delta' || !previous) {
    return previous;
  }
  if (
    previous.runId !== runId ||
    previous.messageId !== messageId ||
    previous.attemptNo !== attemptNo ||
    event.data.offset !== new TextEncoder().encode(previous.text).length ||
    typeof event.data.delta !== 'string'
  ) {
    return null;
  }
  return {
    ...previous,
    text: previous.text + event.data.delta,
    seq: event.seq,
  };
}
