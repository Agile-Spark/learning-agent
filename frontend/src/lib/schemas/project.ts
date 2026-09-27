import { z } from 'zod';
import { badgeEarnedItemSchema } from '@/lib/schemas/badges';

export const projectStatusSchema = z.enum([
  'not_started',
  'in_progress',
  'completed',
]);

export type ProjectStatus = z.infer<typeof projectStatusSchema>;

export const projectStageStatusSchema = z.enum([
  'locked',
  'available',
  'passed',
]);

export type ProjectStageStatus = z.infer<typeof projectStageStatusSchema>;

export const projectProgressSchema = z.object({
  stages_total: z.number().int(),
  stages_completed: z.number().int(),
  percent: z.number().int(),
});

export type ProjectProgress = z.infer<typeof projectProgressSchema>;

export const projectStageItemSchema = z.object({
  id: z.string(),
  stage_code: z.string(),
  order: z.number().int(),
  title: z.string(),
  rubric_ref: z.string(),
  description: z.string().optional().default(''),
  status: z.string(),
  required_checklist: z.array(z.string()).optional().default([]),
  min_artifact_refs: z.number().int().optional().default(1),
  min_summary_chars: z.number().int().optional().default(0),
  artifact_refs: z.array(z.string()).optional().default([]),
  checklist: z.record(z.string(), z.boolean()).optional().default({}),
  summary: z.string().nullable().optional(),
  last_reason_codes: z.array(z.string()).optional().default([]),
  submitted_at: z.string().nullable().optional(),
  completed_at: z.string().nullable().optional(),
});

export type ProjectStageItem = z.infer<typeof projectStageItemSchema>;

export const projectResponseSchema = z.object({
  project_id: z.string(),
  goal_id: z.string(),
  course_version_id: z.string(),
  theme: z.string(),
  title: z.string(),
  completion_project: z.string(),
  status: z.string(),
  progress: projectProgressSchema,
  stages: z.array(projectStageItemSchema),
  created_at: z.string(),
  updated_at: z.string(),
  completed_at: z.string().nullable().optional(),
});

export type ProjectResponse = z.infer<typeof projectResponseSchema>;

export const projectStageSubmitRequestSchema = z.object({
  artifact_refs: z.array(z.string()).optional().default([]),
  checklist: z.record(z.string(), z.boolean()).optional().default({}),
  summary: z.string().nullable().optional(),
  use_fake_judge: z.boolean().optional().default(false),
});

export type ProjectStageSubmitRequest = z.infer<
  typeof projectStageSubmitRequestSchema
>;

export const stageAcceptanceInfoSchema = z.object({
  passed: z.boolean(),
  reason_codes: z.array(z.string()).optional().default([]),
  fake_judge_used: z.boolean().optional().default(false),
  fake_judge_passed: z.boolean().nullable().optional(),
});

export type StageAcceptanceInfo = z.infer<typeof stageAcceptanceInfoSchema>;

export const projectSubmitEventsSchema = z.object({
  project_stage_completed_id: z.string().nullable().optional(),
  badge_awarded_ids: z.array(z.string()).optional().default([]),
});

export const projectStageSubmitResponseSchema = projectResponseSchema.extend({
  acceptance: stageAcceptanceInfoSchema,
  badges_awarded: z.array(badgeEarnedItemSchema).optional().default([]),
  events: projectSubmitEventsSchema.nullable().optional(),
});

export type ProjectStageSubmitResponse = z.infer<
  typeof projectStageSubmitResponseSchema
>;

export function firstAvailableStage(
  stages: ProjectStageItem[]
): ProjectStageItem | null {
  return stages.find((s) => s.status === 'available') ?? null;
}
