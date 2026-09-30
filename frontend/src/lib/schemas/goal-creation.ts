import { z } from 'zod';

export const goalPhaseSchema = z.enum([
  'pending_confirmation',
  'confirmed',
  'studying',
  'completed',
  'archived',
  'deleted',
]);

export type GoalPhase = z.infer<typeof goalPhaseSchema>;

export const goalSyllabusSchema = z.object({
  schema_version: z.literal('SyllabusDraftV1'),
  goal: z.string().min(1),
  title: z.string().min(1),
  version: z.number().int().positive(),
  nodes: z
    .array(
      z.object({
        node_id: z.string().min(1),
        order: z.number().int().positive(),
        title: z.string().min(1),
        description: z.string().min(1),
        suggested_learning_time: z.number().int().positive(),
        difficulty: z.enum(['easy', 'medium', 'hard']),
        knowledge_points: z
          .array(
            z.object({
              name: z.string().min(1),
              description: z.string().min(1),
            })
          )
          .min(3)
          .max(5),
        lesson_script: z.string(),
      })
    )
    .min(1),
  completion_project: z.string().min(1),
});

export type GoalSyllabus = z.infer<typeof goalSyllabusSchema>;

const quotaSchema = z.object({
  limit: z.number().int().nonnegative(),
  used: z.number().int().nonnegative(),
  remaining: z.number().int().nonnegative(),
});

export const goalConversationAcceptedSchema = z.object({
  goal_id: z.string().min(1),
  turn_id: z.string().min(1),
  run_id: z.string().min(1),
  result_status: z.literal('accepted'),
  policy_fingerprint: z.string().min(1),
  clarification: quotaSchema.extend({
    warning_at: z.number().int().positive(),
  }),
  adjustment: quotaSchema,
});

export type GoalConversationAccepted = z.infer<
  typeof goalConversationAcceptedSchema
>;

export const goalTopicCompletionAcceptedSchema = z.object({
  goal_id: z.string().min(1),
  turn_id: z.string().min(1),
  result_status: z.literal('accepted'),
  topic_name: z.string().min(1),
  source_snippet: z.string().min(1),
  extractor_version: z.string().min(1),
  topic_completion_count: z.number().int().positive(),
});

export type GoalTopicCompletionAccepted = z.infer<
  typeof goalTopicCompletionAcceptedSchema
>;

export const goalSyllabusConfirmSchema = z.object({
  goal_id: z.string().min(1),
  goal_phase: z.literal('confirmed'),
  confirmed_version: z.number().int().positive(),
  course_version_id: z.string().min(1),
});

export type GoalSyllabusConfirm = z.infer<typeof goalSyllabusConfirmSchema>;

export const goalCreationSessionSchema = z.object({
  goal_id: z.string().min(1),
  goal_phase: goalPhaseSchema,
  turns: z.array(
    z.object({
      turn_id: z.string(),
      seq: z.number().int().positive(),
      request_id: z.string(),
      role: z.string(),
      kind: z.string(),
      content: z.string(),
      quota_kind: z.string().nullable().optional(),
      accepted_at: z.string(),
      result_status: z.string(),
    })
  ),
  next_before_seq: z.number().int().positive().nullable().optional(),
  composer: z.string(),
  composer_revision: z.number().int().nonnegative(),
  current_question: z.string().nullable().optional(),
  agent_phase: z.string(),
  in_flight_run_id: z.string().nullable().optional(),
  error_code: z.string().nullable().optional(),
  policy_fingerprint: z.string(),
  clarification: quotaSchema.extend({
    warning_at: z.number().int().positive(),
  }),
  adjustment: quotaSchema,
  topic_completion: quotaSchema,
  topic_completion_available: z.boolean(),
  topic_name: z.string().nullable(),
  retryable_generation_request_id: z.string().nullable(),
  current_draft_version: z.number().int().positive().nullable().optional(),
  draft: goalSyllabusSchema.nullable().optional(),
  generation_status: z.string().nullable().optional(),
});

export type GoalCreationSession = z.infer<typeof goalCreationSessionSchema>;
