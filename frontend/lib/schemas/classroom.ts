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
  decision: classroomDecisionPayloadSchema,
  checkpoint_ref: z.string().nullable().optional(),
  request_id: z.string(),
  turn_id: z.string(),
  thread_id: z.string(),
  current_node_id: z.string().nullable().optional(),
  course_version_id: z.string().nullable().optional(),
});

export type ClassroomTurnResponse = z.infer<typeof classroomTurnResponseSchema>;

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

/** SSE durable / hint envelope (OpenAPI example + classroom_sse). */
export const classroomSseEnvelopeSchema = z.object({
  event_id: z.string(),
  thread_id: z.string(),
  occurred_at: z.string().optional(),
  type: z.string(),
  data: z.record(z.string(), z.unknown()).optional().default({}),
});

export type ClassroomSseEnvelope = z.infer<typeof classroomSseEnvelopeSchema>;

export type ClassroomChatRole = 'assistant' | 'user' | 'system';

export type ClassroomChatMessage = {
  id: string;
  role: ClassroomChatRole;
  text: string;
  occurredAt?: string;
};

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
