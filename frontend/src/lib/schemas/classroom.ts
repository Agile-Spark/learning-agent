import { z } from 'zod';

/** Classroom thread phase whitelist (OpenAPI ClassroomPhase). */
export const classroomPhaseSchema = z.enum([
  'TEACHING',
  'CHECKING',
  'REMEDIATING',
  'PAUSED',
  'COMPLETED',
  'INTAKE',
]);

export type ClassroomPhase = z.infer<typeof classroomPhaseSchema>;

/** Dial intensity projection (Policy-owned). */
export const classroomIntensitySchema = z.enum([
  'explain',
  'hint',
  'challenge',
]);

export type ClassroomIntensity = z.infer<typeof classroomIntensitySchema>;

export const classroomDecisionPayloadSchema = z.object({
  decision_id: z.string(),
  action: z.string(),
  script_level: z.string(),
  intensity: z.string(),
  dial: z.number(),
  reason_codes: z.array(z.string()).optional().default([]),
  proposed_transition: z.string().nullable().optional(),
  assessment_needed: z.boolean().optional().default(false),
  prompt_ref: z.record(z.string(), z.string()).nullable().optional(),
  usage: z.record(z.string(), z.number()).nullable().optional(),
  raw_model_ref: z.string().nullable().optional(),
});

export type ClassroomDecisionPayload = z.infer<
  typeof classroomDecisionPayloadSchema
>;

/** N-04 path_index_v1 — shared by Goal + Thread (OpenAPI LearningProgressPayload). */
export const learningProgressSchema = z.object({
  current_node_id: z.string().nullable().optional(),
  current_node_title: z.string().nullable().optional(),
  phase: z.string(),
  completed_count: z.number().int().nonnegative(),
  total_count: z.number().int().nonnegative(),
  projection: z.string().optional().default('path_index_v1'),
});

export type LearningProgress = z.infer<typeof learningProgressSchema>;

/** N-01 B2/B3 — OpenAPI ContextMetaPayload (`context_used` drives B2). */
export const contextMetaReferencePreviewSchema = z.object({
  role: z.string(),
  text_preview: z.string(),
});

export const contextMetaSchema = z.object({
  context_used: z.boolean().optional().default(false),
  recent_turns_injected: z.number().int().nonnegative().optional().default(0),
  truncated: z.boolean().optional().default(false),
  current_message_included: z.boolean().optional().default(true),
  reference_preview: z
    .array(contextMetaReferencePreviewSchema)
    .optional()
    .default([]),
  degraded: z.boolean().optional().default(false),
  degrade_reason: z.string().nullable().optional(),
});

export type ContextMeta = z.infer<typeof contextMetaSchema>;

export const classroomThreadResponseSchema = z.object({
  id: z.string().min(1),
  goal_id: z.string().min(1),
  phase: classroomPhaseSchema,
  current_node_id: z.string().nullable().optional(),
  checkpoint_ref: z.string().nullable().optional(),
  recent_event_ids: z.array(z.string()).optional().default([]),
  course_version_id: z.string().nullable().optional(),
  intensity: z.string().nullable().optional(),
  dial: z.number().nullable().optional(),
  script_level: z.string().nullable().optional(),
  same_level_attempt_count: z.number().int().nullable().optional(),
  help_pending_retest: z.boolean().nullable().optional(),
  schema_version: z.number().int().nullable().optional(),
  opening_message: z.string().nullable().optional(),
  learning_progress: learningProgressSchema.nullable().optional(),
  /** Saved node script when the thread is bound to a confirmed plan. */
  lesson_script: z.string().nullable().optional(),
});

export type ClassroomThreadResponse = z.infer<
  typeof classroomThreadResponseSchema
>;

export const classroomTurnRequestSchema = z.object({
  message: z.string().min(1),
});

export type ClassroomTurnRequest = z.infer<typeof classroomTurnRequestSchema>;

export const classroomTurnResponseSchema = z.object({
  assistant_message: z.string(),
  phase: classroomPhaseSchema,
  /** Omitted from streamed snapshots. Never render this payload. */
  decision: classroomDecisionPayloadSchema.optional(),
  checkpoint_ref: z.string().nullable().optional(),
  request_id: z.string(),
  turn_id: z.string(),
  thread_id: z.string(),
  current_node_id: z.string().nullable().optional(),
  course_version_id: z.string().nullable().optional(),
  context_meta: contextMetaSchema.nullable().optional(),
  debug_context: z.record(z.string(), z.unknown()).nullable().optional(),
});

export type ClassroomTurnResponse = z.infer<typeof classroomTurnResponseSchema>;

/** GET /classroom/threads/{id}/history — N-03 hydrate. */
export const classroomHistoryEventSchema = z.object({
  event_id: z.string(),
  seq: z.number().int().positive(),
  type: z.string(),
  occurred_at: z.string(),
  data: z.record(z.string(), z.unknown()).optional().default({}),
});

export type ClassroomHistoryEvent = z.infer<typeof classroomHistoryEventSchema>;

export const classroomHistoryResponseSchema = z.object({
  thread_id: z.string(),
  phase: classroomPhaseSchema,
  current_node_id: z.string().nullable().optional(),
  events: z.array(classroomHistoryEventSchema).optional().default([]),
  has_more: z.boolean().optional().default(false),
  request_id: z.string(),
});

export type ClassroomHistoryResponse = z.infer<
  typeof classroomHistoryResponseSchema
>;

export const classroomHelpResponseSchema = z.object({
  thread_id: z.string(),
  intensity: z.string(),
  dial: z.number(),
  script_level: z.string(),
  help_pending_retest: z.boolean().optional().default(true),
  reason_codes: z.array(z.string()).optional().default([]),
  checkpoint_ref: z.string().nullable().optional(),
  phase: classroomPhaseSchema,
  request_id: z.string(),
  force_action: z.string().optional().default('explain'),
});

export type ClassroomHelpResponse = z.infer<typeof classroomHelpResponseSchema>;

/** SSE durable / hint envelope (v1 + v2 journal). */
export const classroomSseEnvelopeSchema = z.object({
  event_id: z.string(),
  thread_id: z.string(),
  occurred_at: z.string().optional(),
  type: z.string(),
  seq: z.number().int().nonnegative().optional(),
  schema_version: z.number().int().optional(),
  run_id: z.string().nullable().optional(),
  data: z.record(z.string(), z.unknown()).optional().default({}),
});

export type ClassroomSseEnvelope = z.infer<typeof classroomSseEnvelopeSchema>;

export type ClassroomChatRole = 'assistant' | 'user' | 'system' | 'notice';

export type ClassroomNoticeKind =
  't05_a' | 't05_b' | 'limited_help' | 'generic';

export type ClassroomChatMessage = {
  id: string;
  role: ClassroomChatRole;
  text: string;
  runId?: string | null;
  occurredAt?: string;
  /** N-01 B2/B3 — only from Turn REST (or history payload), never inferred from bubble count. */
  contextMeta?: ContextMeta | null;
  /** Transient B1 failure bubble (local only). */
  turnError?: boolean;
  /** Pending text for retry after B1 failure. */
  retryText?: string;
  /** Conversation-primary T05 / limited notice (not toast-only). */
  noticeKind?: ClassroomNoticeKind;
};

/** Map history events → chat bubbles (user / assistant / notice). */
export function historyEventsToMessages(
  events: ClassroomHistoryEvent[]
): ClassroomChatMessage[] {
  const messages: ClassroomChatMessage[] = [];
  for (const event of events) {
    if (
      event.type !== 'user_message' &&
      event.type !== 'assistant_message' &&
      event.type !== 'notice' &&
      event.type !== 'message.committed'
    ) {
      continue;
    }
    const text = event.data.text;
    if (typeof text !== 'string' || !text.trim()) {
      continue;
    }
    if (event.type === 'notice' || event.data.part_kind === 'notice') {
      const kindRaw =
        typeof event.data.notice_kind === 'string'
          ? event.data.notice_kind
          : typeof event.data.outcome_class === 'string'
            ? event.data.outcome_class
            : 'generic';
      messages.push({
        id: event.event_id,
        role: 'notice',
        text,
        occurredAt: event.occurred_at,
        noticeKind: mapNoticeKind(kindRaw),
      });
      continue;
    }
    let contextMeta: ContextMeta | null | undefined;
    if (event.type === 'assistant_message') {
      const raw = event.data.context_meta;
      if (raw && typeof raw === 'object') {
        const parsed = contextMetaSchema.safeParse(raw);
        contextMeta = parsed.success ? parsed.data : null;
      }
    }
    messages.push({
      id: event.event_id,
      role: event.type === 'user_message' ? 'user' : 'assistant',
      text,
      occurredAt: event.occurred_at,
      contextMeta,
    });
  }
  return messages;
}

function mapNoticeKind(raw: string): ClassroomNoticeKind {
  if (
    raw === 't05_a' ||
    raw === 't05_a_failed' ||
    raw === 'authority_unavailable'
  ) {
    return 't05_a';
  }
  if (
    raw === 't05_b' ||
    raw === 't05_b_degraded' ||
    raw === 'degraded' ||
    raw === 'succeeded_degraded'
  ) {
    return 't05_b';
  }
  if (raw === 'limited_help' || raw === 'limited') {
    return 'limited_help';
  }
  return 'generic';
}

/** Display label for「学到哪」— prefer title over bare node id. */
export function learningProgressNodeLabel(
  progress: LearningProgress | null | undefined,
  fallbackNodeId?: string | null
): string | null {
  const title = progress?.current_node_title?.trim();
  if (title) {
    return title;
  }
  const id = progress?.current_node_id ?? fallbackNodeId;
  return id?.trim() ? id : null;
}

/** Normalize intensity for read-only display; unknown → null. */
export function normalizeIntensity(
  value: string | null | undefined
): ClassroomIntensity | null {
  if (value === 'explain' || value === 'hint' || value === 'challenge') {
    return value;
  }
  return null;
}

/** Phases shown as primary teaching labels in P0 UI. */
export function isPrimaryClassroomPhase(
  phase: ClassroomPhase
): phase is 'TEACHING' | 'CHECKING' | 'REMEDIATING' {
  return (
    phase === 'TEACHING' || phase === 'CHECKING' || phase === 'REMEDIATING'
  );
}
