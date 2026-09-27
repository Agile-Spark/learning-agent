import { z } from 'zod';
import type { DiagnosticQuestion, GoalStatus } from '@/lib/schemas/goals';

/** Query key that keeps the diagnostic draft on this page across refresh. */
export const GOAL_SEARCH_PARAM = 'goal';

const messageSchema = z.object({
  id: z.string().min(1),
  role: z.enum(['user', 'assistant']),
  text: z.string().min(1),
});

const questionSchema = z.object({
  question_id: z.string().min(1),
  question: z.string(),
});

const snapshotSchema = z.object({
  version: z.literal(1),
  goalId: z.string().min(1),
  messages: z.array(messageSchema),
  currentQuestion: questionSchema.nullable(),
  answeredCount: z.number().int().nonnegative(),
  requiredCount: z.number().int().positive().nullable(),
  quotaReached: z.boolean(),
  composer: z.string(),
});

export type DraftMessage = z.infer<typeof messageSchema>;

export type DraftSnapshot = z.infer<typeof snapshotSchema>;

const STORAGE_PREFIX = 'la.goals-dashboard.v1:';

export function draftStorageKey(goalId: string): string {
  return `${STORAGE_PREFIX}${goalId}`;
}

export function readGoalParam(params: {
  get(name: string): string | null;
}): string | null {
  const value = params.get(GOAL_SEARCH_PARAM)?.trim() ?? '';
  return value.length > 0 ? value : null;
}

export function goalSearchHref(pathname: string, goalId: string): string {
  const params = new URLSearchParams();
  params.set(GOAL_SEARCH_PARAM, goalId);
  return `${pathname}?${params.toString()}`;
}

export function readDraftSnapshot(
  storage: Pick<Storage, 'getItem'>,
  goalId: string
): DraftSnapshot | null {
  try {
    const raw = storage.getItem(draftStorageKey(goalId));
    if (!raw) {
      return null;
    }
    const parsed = snapshotSchema.safeParse(JSON.parse(raw));
    if (!parsed.success || parsed.data.goalId !== goalId) {
      return null;
    }
    return parsed.data;
  } catch {
    return null;
  }
}

export function writeDraftSnapshot(
  storage: Pick<Storage, 'setItem'>,
  snapshot: DraftSnapshot
): void {
  storage.setItem(draftStorageKey(snapshot.goalId), JSON.stringify(snapshot));
}

/** Statuses that still belong on the home diagnostic composer. */
export function isDashboardDraftStatus(status: GoalStatus): boolean {
  return (
    status === 'draft' || status === 'clarifying' || status === 'diagnosing'
  );
}

export function settledMessages<
  T extends {
    id: string;
    role: 'user' | 'assistant';
    text: string;
    pending?: boolean;
    streaming?: boolean;
  },
>(messages: T[]): DraftMessage[] {
  return messages.flatMap((message) => {
    if (message.pending || message.streaming) {
      return [];
    }
    const text = message.text.trim();
    if (!text) {
      return [];
    }
    return [{ id: message.id, role: message.role, text }];
  });
}

export function mergeRestoredThread(input: {
  cached: DraftMessage[];
  rawText: string;
  createdAck: string;
  question: DiagnosticQuestion | null;
  quotaReached: boolean;
  quotaHint: string;
}): {
  messages: DraftMessage[];
  currentQuestion: DiagnosticQuestion | null;
} {
  const messages: DraftMessage[] =
    input.cached.length > 0
      ? input.cached.map((message) => ({ ...message }))
      : [
          { id: 'resume-user', role: 'user', text: input.rawText },
          { id: 'resume-ack', role: 'assistant', text: input.createdAck },
        ];

  if (input.quotaReached) {
    const hasHint = messages.some(
      (message) =>
        message.role === 'assistant' && message.text === input.quotaHint
    );
    if (!hasHint) {
      messages.push({
        id: 'resume-quota',
        role: 'assistant',
        text: input.quotaHint,
      });
    }
    return { messages, currentQuestion: null };
  }

  const questionText = input.question?.question.trim() ?? '';
  if (input.question && questionText) {
    const hasQuestion = messages.some(
      (message) => message.role === 'assistant' && message.text === questionText
    );
    if (!hasQuestion) {
      messages.push({
        id: `resume-q-${input.question.question_id}`,
        role: 'assistant',
        text: questionText,
      });
    }
    return { messages, currentQuestion: input.question };
  }

  return { messages, currentQuestion: null };
}
