import { z } from 'zod';
import { learningProgressSchema } from '@/lib/schemas/classroom';

/** Goal status machine (architecture 02 §5.3 / OpenAPI GoalStatus). */
export const goalStatusSchema = z.enum([
  'draft',
  'clarifying',
  'diagnosing',
  'plan_ready',
  'awaiting_confirmation',
  'active',
  'paused',
  'completed',
  'archived',
]);

export type GoalStatus = z.infer<typeof goalStatusSchema>;

export const goalResponseSchema = z.object({
  id: z.string(),
  owner_user_id: z.string(),
  raw_text: z.string(),
  status: goalStatusSchema,
  course_version_id: z.string().nullable().optional(),
  parsed_fields: z.record(z.string(), z.unknown()).default({}),
  plan_json: z.record(z.string(), z.unknown()).nullable().optional(),
  /** N-04: null when goal has not entered classroom yet. */
  learning_progress: learningProgressSchema.nullable().optional(),
  created_at: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
});

export type Goal = z.infer<typeof goalResponseSchema>;

export const goalListResponseSchema = z.object({
  items: z.array(goalResponseSchema),
  next_cursor: z.string().nullable().optional(),
});

export type GoalListResponse = z.infer<typeof goalListResponseSchema>;

export const goalCreateRequestSchema = z.object({
  raw_text: z.string().min(1).max(4000),
});

export type GoalCreateRequest = z.infer<typeof goalCreateRequestSchema>;

export const goalClarifyRequestSchema = z.object({
  answers: z.record(z.string(), z.string()).optional(),
  message: z.string().max(4000).nullable().optional(),
});

export type GoalClarifyRequest = z.infer<typeof goalClarifyRequestSchema>;

export const goalClarifyResponseSchema = z.object({
  goal: goalResponseSchema,
  ambiguities: z.array(z.string()).default([]),
  next_question: z.string().nullable().optional(),
  next_field: z.string().nullable().optional(),
  confirmed_fields: z.array(z.string()).default([]),
});

export type GoalClarifyResponse = z.infer<typeof goalClarifyResponseSchema>;

export const diagnosticItemOptionSchema = z.object({
  id: z.string(),
  label: z.string(),
});

export const diagnosticItemPublicSchema = z.object({
  question_id: z.string(),
  order: z.number().int(),
  skill_theme: z.string(),
  item_type: z.string(),
  stem: z.string(),
  options: z.array(diagnosticItemOptionSchema).nullable().optional(),
  estimated_seconds: z.number().int().positive(),
});

export type DiagnosticItemPublic = z.infer<typeof diagnosticItemPublicSchema>;

export const diagnosticThemeHintSchema = z.object({
  theme: z.string(),
  level_hint: z.string(),
  evidence_question_ids: z.array(z.string()).default([]),
});

export const capabilitySummarySchema = z.object({
  schema_version: z.number().int().optional().default(1),
  bank_ref: z.string().optional().default('diagnostic_bank_v0_mock'),
  themes: z.array(diagnosticThemeHintSchema).default([]),
  narrative: z.string(),
  path_hint: z.string().nullable().optional(),
  confidence: z.number().min(0).max(1).optional().default(0.6),
  disclaimer: z.string(),
});

export type CapabilitySummary = z.infer<typeof capabilitySummarySchema>;

export const misconceptionCandidateSchema = z.object({
  id: z.string(),
  label: z.string(),
  theme: z.string(),
  source_question_id: z.string(),
  status: z.string().optional().default('candidate'),
});

export const diagnosticProgressSchema = z.object({
  answered_ids: z.array(z.string()).default([]),
});

export const diagnosticSessionResponseSchema = z.object({
  goal_id: z.string(),
  goal_status: goalStatusSchema,
  bank_ref: z.string().optional().default('diagnostic_bank_v0_mock'),
  bank_version: z.string().optional().default('0.1.0'),
  session_status: z.string(),
  answered_count: z.number().int().nonnegative(),
  required_question_count: z.number().int().positive().optional().default(4),
  current_item: diagnosticItemPublicSchema.nullable().optional(),
  progress: diagnosticProgressSchema.optional().default({ answered_ids: [] }),
  capability_summary: capabilitySummarySchema.nullable().optional(),
  misconceptions_candidates: z.array(misconceptionCandidateSchema).default([]),
  request_id: z.string(),
});

export type DiagnosticSessionResponse = z.infer<
  typeof diagnosticSessionResponseSchema
>;

export const diagnosticAnswerPayloadSchema = z.object({
  kind: z.string(),
  option_id: z.string().nullable().optional(),
  text: z.string().max(2000).nullable().optional(),
});

export const diagnosticAnswerRequestSchema = z.object({
  question_id: z.string(),
  answer: diagnosticAnswerPayloadSchema,
  client_answer_id: z.string().nullable().optional(),
});

export type DiagnosticAnswerRequest = z.infer<
  typeof diagnosticAnswerRequestSchema
>;

export const answerResultSchema = z.object({
  verdict: z.string(),
  score: z.number(),
  misconception_ids: z.array(z.string()).default([]),
  feedback_short: z.string().optional().default(''),
});

export const diagnosticAnswerResponseSchema = z.object({
  goal_id: z.string(),
  goal_status: goalStatusSchema,
  bank_ref: z.string().optional().default('diagnostic_bank_v0_mock'),
  question_id: z.string(),
  result: answerResultSchema,
  answered_count: z.number().int().nonnegative(),
  required_question_count: z.number().int().positive().optional().default(4),
  session_status: z.string(),
  next_item: diagnosticItemPublicSchema.nullable().optional(),
  capability_summary: capabilitySummarySchema.nullable().optional(),
  misconceptions_candidates: z.array(misconceptionCandidateSchema).default([]),
  request_id: z.string(),
});

export type DiagnosticAnswerResponse = z.infer<
  typeof diagnosticAnswerResponseSchema
>;

export const planNodeSchema = z.object({
  node_id: z.string(),
  order: z.number().int().positive(),
  title: z.string(),
  prereqs: z.array(z.string()).default([]),
  skipped: z.boolean().optional().default(false),
  skip_reason: z.string().nullable().optional(),
});

export type PlanNode = z.infer<typeof planNodeSchema>;

export const planPathSchema = z.object({
  node_count: z.number().int().positive(),
  nodes: z.array(planNodeSchema).min(1),
});

export const diagnosticAdvisorySchema = z.object({
  source: z.string().optional().default('diagnostic_json'),
  bank_ref: z.string().optional().default('diagnostic_bank_v0_mock'),
  capability_summary: z
    .union([capabilitySummarySchema, z.record(z.string(), z.unknown())])
    .nullable()
    .optional(),
  misconceptions_candidates: z.array(misconceptionCandidateSchema).default([]),
  used_for_routing: z.boolean().optional().default(false),
});

export const planDocumentSchema = z.object({
  schema_version: z.number().int().optional().default(1),
  catalog_ref: z.string().optional().default('course_catalog_v0_mock'),
  catalog_version: z.string().optional().default('0.1.0'),
  course_version_id: z.string().min(1),
  course_slug: z.string(),
  course_title: z.string(),
  locked: z.boolean().optional().default(false),
  revision_status: z.string().optional().default('current'),
  path: planPathSchema,
  explanation: z.string(),
  disclaimer: z.string(),
  diagnostic_advisory: diagnosticAdvisorySchema,
  schedule_hint: z.string().optional().default(''),
  generated_at: z.string().nullable().optional(),
});

export type PlanDocument = z.infer<typeof planDocumentSchema>;

export const planPreviewResponseSchema = z.object({
  goal_id: z.string(),
  goal_status: goalStatusSchema,
  course_version_id: z.string().nullable().optional(),
  plan: planDocumentSchema,
  can_confirm: z.boolean(),
  request_id: z.string(),
});

export type PlanPreviewResponse = z.infer<typeof planPreviewResponseSchema>;

export const planConfirmRequestSchema = z.object({
  course_version_id: z.string().min(1),
  client_confirm_id: z.string().nullable().optional(),
});

export type PlanConfirmRequest = z.infer<typeof planConfirmRequestSchema>;

export const planConfirmResponseSchema = z.object({
  goal_id: z.string(),
  goal_status: goalStatusSchema,
  course_version_id: z.string().min(1),
  plan: planDocumentSchema,
  classroom_thread_id: z.string().nullable().optional(),
  request_id: z.string(),
});

export type PlanConfirmResponse = z.infer<typeof planConfirmResponseSchema>;

export const planReviseRequestSchema = z.object({
  reason: z.string().max(200).nullable().optional(),
});

export type PlanReviseRequest = z.infer<typeof planReviseRequestSchema>;

export const planReviseResponseSchema = z.object({
  goal_id: z.string(),
  goal_status: goalStatusSchema,
  course_version_id: z.string().nullable().optional(),
  plan: planDocumentSchema,
  can_confirm: z.boolean().optional().default(false),
  request_id: z.string(),
});

export type PlanReviseResponse = z.infer<typeof planReviseResponseSchema>;

/** UI phase derived from goal.status for rendering. */
export type GoalUiPhase =
  'clarify' | 'diagnostic' | 'plan' | 'active' | 'other';

export function goalUiPhase(status: GoalStatus): GoalUiPhase {
  switch (status) {
    case 'draft':
    case 'clarifying':
      return 'clarify';
    case 'diagnosing':
      return 'diagnostic';
    case 'plan_ready':
    case 'awaiting_confirmation':
      return 'plan';
    case 'active':
      return 'active';
    default:
      return 'other';
  }
}

/** Whether the goal may show the classroom entry (status === active only). */
export function canEnterClassroom(status: GoalStatus): boolean {
  return status === 'active';
}
