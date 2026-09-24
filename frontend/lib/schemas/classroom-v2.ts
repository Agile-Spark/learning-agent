import { z } from 'zod';

/**
 * Classroom v2 schemas — aligned to 玄武短注 + `contracts.py`（勿自造冲突字段）。
 * @see docs/initiatives/RELEASE-1.0/specs/玄武-RELEASE-1.0-切片4-IMP5d-API短注.md
 */

/** Backend RunStatus (contracts.RunStatus). */
export const classroomV2RunStatusSchema = z.enum([
  'queued',
  'running',
  'waiting',
  'cancel_requested',
  'succeeded',
  'failed',
  'cancelled',
  'recovering',
]);

export type ClassroomV2RunStatus = z.infer<typeof classroomV2RunStatusSchema>;

export const classroomV2OutcomeSchema = z
  .enum(['completed', 'limited', 'failed', 'cancelled'])
  .nullable()
  .optional();

export const classroomV2ActiveRunSchema = z.object({
  run_id: z.string().min(1),
  status: classroomV2RunStatusSchema,
  outcome: classroomV2OutcomeSchema,
  original_task_completed: z.boolean().nullable().optional(),
  task_semantics: z.string().nullable().optional(),
  attempt_no: z.number().int().optional().default(0),
  cancel_requested: z.boolean().optional().default(false),
});

export type ClassroomV2ActiveRun = z.infer<typeof classroomV2ActiveRunSchema>;

export const classroomV2JournalEventSchema = z.object({
  event_id: z.string(),
  thread_id: z.string(),
  seq: z.number().int().nonnegative(),
  type: z.string(),
  schema_version: z.number().int().optional().default(1),
  run_id: z.string().nullable().optional(),
  data: z.record(z.string(), z.unknown()).optional().default({}),
});

export type ClassroomV2JournalEvent = z.infer<
  typeof classroomV2JournalEventSchema
>;

export const classroomV2NoticeSchema = z.object({
  seq: z.number().int().optional(),
  notice_code: z.string(),
  run_id: z.string().nullable().optional(),
  event_type: z.string().optional(),
  text: z.string().optional(),
});

export type ClassroomV2Notice = z.infer<typeof classroomV2NoticeSchema>;

export const classroomV2SnapshotSchema = z.object({
  thread_id: z.string().min(1),
  goal_id: z.string().min(1),
  curriculum_version: z.string().optional().default(''),
  business_version: z.number().int().optional().default(0),
  last_seq: z.number().int().nonnegative(),
  can_send: z.boolean(),
  can_send_block_reason: z.string().nullable().optional(),
  active_run: classroomV2ActiveRunSchema.nullable().optional(),
  messages: z.array(z.record(z.string(), z.unknown())).optional().default([]),
  notices: z.array(classroomV2NoticeSchema).optional().default([]),
  draft: z.record(z.string(), z.unknown()).nullable().optional(),
  waiting: z.record(z.string(), z.unknown()).nullable().optional(),
  recent_events: z.array(classroomV2JournalEventSchema).optional().default([]),
});

export type ClassroomV2Snapshot = z.infer<typeof classroomV2SnapshotSchema>;

export const classroomV2ApprovalSchema = z.object({
  approval_id: z.string().min(1),
  action_id: z.string().min(1),
  snapshot_hash: z.string().min(1),
  parameter_hash: z.string().min(1),
  expires_at: z.string().datetime(),
  status: z.enum(['pending', 'approved', 'rejected', 'expired', 'consumed']),
  version: z.number().int().positive(),
});

export type ClassroomV2Approval = z.infer<typeof classroomV2ApprovalSchema>;

export const classroomV2ApprovalDecisionSchema = z.object({
  decision: z.enum(['approve', 'reject']),
  expected_version: z.number().int().positive(),
});

export const classroomV2JournalPageSchema = z.object({
  thread_id: z.string(),
  last_seq: z.number().int().nonnegative(),
  after_seq: z.number().int().nonnegative(),
  events: z.array(classroomV2JournalEventSchema).optional().default([]),
});

export type ClassroomV2JournalPage = z.infer<
  typeof classroomV2JournalPageSchema
>;

export const classroomV2ThreadMetaSchema = z.object({
  thread_id: z.string().min(1),
  goal_id: z.string().min(1),
  curriculum_version: z.string().optional(),
  business_version: z.number().int().optional(),
  active_run_id: z.string().nullable().optional(),
  event_head: z.number().int().optional(),
});

export type ClassroomV2ThreadMeta = z.infer<typeof classroomV2ThreadMetaSchema>;

export const classroomV2CreateThreadRequestSchema = z.object({
  goal_id: z.string().min(1),
  curriculum_version: z.string().min(1),
  business_version: z.number().int().optional(),
  thread_id: z.string().min(1).optional(),
});

export type ClassroomV2CreateThreadRequest = z.infer<
  typeof classroomV2CreateThreadRequestSchema
>;

export const classroomV2AcceptRunRequestSchema = z.object({
  intent: z.enum(['user_turn', 'request_help']),
  input: z.record(z.string(), z.unknown()).optional().default({}),
  context_refs: z
    .array(
      z.object({
        ref: z.string(),
        ref_type: z.string(),
      })
    )
    .optional()
    .default([]),
  expected_resource_version: z.number().int().nullable().optional(),
});

export type ClassroomV2AcceptRunRequest = z.infer<
  typeof classroomV2AcceptRunRequestSchema
>;

export const classroomV2AcceptRunResponseSchema = z.object({
  run_id: z.string(),
  thread_id: z.string(),
  status: z.string(),
  task_semantics: z.string().nullable().optional(),
  attempt_no: z.number().int().optional(),
  replayed: z.boolean().optional().default(false),
});

export type ClassroomV2AcceptRunResponse = z.infer<
  typeof classroomV2AcceptRunResponseSchema
>;

export const classroomV2CancelResponseSchema = z.object({
  run_id: z.string(),
  thread_id: z.string(),
  status: classroomV2RunStatusSchema,
  cancel_requested: z.boolean(),
  replayed: z.boolean().optional().default(false),
});

export type ClassroomV2CancelResponse = z.infer<
  typeof classroomV2CancelResponseSchema
>;

export const classroomV2RunResponseSchema = z.object({
  run_id: z.string(),
  thread_id: z.string(),
  status: classroomV2RunStatusSchema,
  outcome: classroomV2OutcomeSchema,
  original_task_completed: z.boolean().nullable().optional(),
  task_semantics: z.string().nullable().optional(),
  attempt_no: z.number().int().optional(),
  cancel_requested: z.boolean().optional().default(false),
});

export type ClassroomV2RunResponse = z.infer<
  typeof classroomV2RunResponseSchema
>;

/** MessageView — GET .../messages 投影项（IMP-18c／§4.1）. */
export const classroomV2MessageRoleSchema = z.enum([
  'user',
  'assistant',
  'system',
  'notice',
]);

export const classroomV2MessageViewSchema = z.object({
  seq: z.number().int().nonnegative(),
  event_id: z.string().min(1),
  type: z.string().min(1),
  role: classroomV2MessageRoleSchema.nullable().optional(),
  run_id: z.string().nullable().optional(),
  content: z.string().nullable().optional(),
  parts: z.array(z.record(z.string(), z.unknown())).optional().default([]),
  data: z.record(z.string(), z.unknown()).optional().default({}),
});

export type ClassroomV2MessageView = z.infer<
  typeof classroomV2MessageViewSchema
>;

/** MessagesPage — GET .../messages?before_seq=&limit=（IMP-18c）. */
export const classroomV2MessagesPageSchema = z.object({
  thread_id: z.string().min(1),
  last_seq: z.number().int().nonnegative(),
  before_seq: z.number().int().positive(),
  has_more: z.boolean().optional().default(false),
  messages: z.array(classroomV2MessageViewSchema).optional().default([]),
});

export type ClassroomV2MessagesPage = z.infer<
  typeof classroomV2MessagesPageSchema
>;
