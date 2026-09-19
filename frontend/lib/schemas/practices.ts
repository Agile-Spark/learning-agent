import { z } from 'zod';

/** Sandbox run status machine (OpenAPI PracticeRunResponse.status). */
export const practiceRunStatusSchema = z.enum([
  'queued',
  'running',
  'succeeded',
  'failed',
  'timeout',
  'unknown',
]);

export type PracticeRunStatus = z.infer<typeof practiceRunStatusSchema>;

export const TERMINAL_RUN_STATUSES = new Set<PracticeRunStatus>([
  'succeeded',
  'failed',
  'timeout',
  'unknown',
]);

export function isTerminalRunStatus(status: string): boolean {
  return TERMINAL_RUN_STATUSES.has(status as PracticeRunStatus);
}

/**
 * Timeout or isolation unavailable (503 / SANDBOX_UNAVAILABLE).
 * Not used when code ran and checks failed.
 */
export function isPracticeSystemFault(input: {
  httpStatus?: number;
  code?: string | null;
  runStatus?: string | null;
}): boolean {
  if (input.httpStatus === 503) {
    return true;
  }
  if (input.code === 'SANDBOX_UNAVAILABLE') {
    return true;
  }
  return input.runStatus === 'timeout' || input.runStatus === 'unknown';
}

export const practiceResponseSchema = z.object({
  id: z.string(),
  user_id: z.string(),
  goal_id: z.string().nullable().optional(),
  node_id: z.string().nullable().optional(),
  title: z.string(),
  language: z.string().nullable().optional(),
  latest_snapshot_id: z.string().nullable().optional(),
  source: z.string().nullable().optional(),
  created_at: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
});

export type Practice = z.infer<typeof practiceResponseSchema>;

export const practiceListResponseSchema = z.object({
  items: z.array(practiceResponseSchema),
  next_cursor: z.string().nullable().optional(),
});

export type PracticeListResponse = z.infer<typeof practiceListResponseSchema>;

export const practiceCreateRequestSchema = z.object({
  title: z.string().min(1).max(200),
  goal_id: z.string().nullable().optional(),
  node_id: z.string().nullable().optional(),
  thread_id: z.string().nullable().optional(),
  language: z.string().nullable().optional(),
});

export type PracticeCreateRequest = z.infer<typeof practiceCreateRequestSchema>;

export const practiceCodePutRequestSchema = z.object({
  content: z.string(),
  language: z.string().nullable().optional(),
});

export type PracticeCodePutRequest = z.infer<
  typeof practiceCodePutRequestSchema
>;

export const practiceCodeSnapshotResponseSchema = z.object({
  id: z.string(),
  practice_id: z.string(),
  object_key: z.string(),
  checksum: z.string(),
  language: z.string(),
  created_at: z.string().nullable().optional(),
});

export type PracticeCodeSnapshot = z.infer<
  typeof practiceCodeSnapshotResponseSchema
>;

export const practiceSnapshotSourceSchema = z.object({
  id: z.string(),
  language: z.string(),
  content: z.string(),
  created_at: z.string(),
});

export type PracticeSnapshotSource = z.infer<
  typeof practiceSnapshotSourceSchema
>;

export const practiceSnapshotListResponseSchema = z.object({
  items: z.array(practiceSnapshotSourceSchema),
});

export type PracticeSnapshotListResponse = z.infer<
  typeof practiceSnapshotListResponseSchema
>;

export const ruleVerdictPayloadSchema = z.object({
  passed: z.boolean(),
  failed_checks: z.array(z.record(z.string(), z.unknown())).default([]),
  layer: z.string().optional().default('can_do'),
  reason_codes: z.array(z.string()).default([]),
});

export type RuleVerdictPayload = z.infer<typeof ruleVerdictPayloadSchema>;

export const practiceRunRequestSchema = z.object({
  rule_eval: z.record(z.string(), z.unknown()).nullable().optional(),
  fixture: z.record(z.string(), z.unknown()).nullable().optional(),
  snapshot_id: z.string().nullable().optional(),
  model_suggestion: z.record(z.string(), z.unknown()).nullable().optional(),
});

export type PracticeRunRequest = z.infer<typeof practiceRunRequestSchema>;

export const practiceRunResponseSchema = z.object({
  id: z.string(),
  practice_id: z.string(),
  status: z.string(),
  event_type: z.string().nullable().optional(),
  verdict: ruleVerdictPayloadSchema.nullable().optional(),
  evidence_candidate_id: z.string().nullable().optional(),
  evidence_candidate: z.record(z.string(), z.unknown()).nullable().optional(),
  snapshot_id: z.string().nullable().optional(),
  quota_units: z.number().int().optional().default(1),
  goal_id: z.string().nullable().optional(),
  node_id: z.string().nullable().optional(),
  thread_id: z.string().nullable().optional(),
  request_id: z.string(),
  mastery_updated: z.boolean().optional().default(false),
  skip_allowed: z.boolean().optional().default(false),
  stdout: z.string().optional().default(''),
  stderr: z.string().optional().default(''),
  exit_code: z.number().int().nullable().optional(),
});

export type PracticeRun = z.infer<typeof practiceRunResponseSchema>;
