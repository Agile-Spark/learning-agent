import { z } from 'zod';
import { learningProgressSchema } from '@/lib/schemas/classroom';

/** Goal status machine (architecture 02 §5.3 / OpenAPI GoalStatus). */
export const goalStatusSchema = z.enum([
  'draft',
  'clarifying',
  'diagnosing',
  'generating',
  'generation_failed',
  'plan_ready',
  'awaiting_confirmation',
  'active',
  'paused',
  'completed',
  'archived',
  'deleted',
]);

export type GoalStatus = z.infer<typeof goalStatusSchema>;

export const goalResponseSchema = z.object({
  id: z.string(),
  owner_user_id: z.string(),
  raw_text: z.string(),
  status: goalStatusSchema,
  goal_phase: z
    .enum([
      'pending_confirmation',
      'confirmed',
      'studying',
      'completed',
      'archived',
      'deleted',
    ])
    .optional(),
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

export const goalPhaseSchema = z.enum([
  'pending_confirmation',
  'confirmed',
  'studying',
  'completed',
  'archived',
  'deleted',
]);
export type GoalPhase = z.infer<typeof goalPhaseSchema>;
export const goalListSortSchema = z.enum([
  'updated_at',
  'created_at',
  'progress',
]);
export type GoalListSort = z.infer<typeof goalListSortSchema>;

export const learningRecordFeedbackSchema = z.object({
  summary: z.string().nullable().optional(),
  next_step: z.string().nullable().optional(),
  status: z.string().optional(),
  evidence_refs: z.array(z.string()).optional().default([]),
});
export type LearningRecordFeedback = z.infer<
  typeof learningRecordFeedbackSchema
>;

export const learningRecordSchema = z.object({
  record_id: z.string(),
  event_id: z.string().optional(),
  occurred_at: z.string(),
  node_id: z.string().nullable().optional(),
  node_title: z.string().nullable().optional(),
  event_type: z.string().optional(),
  action: z.string().optional(),
  result: z.string().optional(),
  summary: z.string().optional(),
  evidence_refs: z.array(z.string()).optional().default([]),
  next_step: z.string().nullable().optional(),
  feedback: learningRecordFeedbackSchema.nullable().optional(),
});
export type LearningRecord = z.infer<typeof learningRecordSchema>;

export const goalDeletionResponseSchema = z.object({
  request_id: z.string(),
  goal_id: z.string(),
  status: z.string(),
  error_code: z.string().nullable().optional(),
});

export type GoalDeletionResponse = z.infer<typeof goalDeletionResponseSchema>;

export const goalProfileResponseSchema = z.object({
  user_id: z.string(),
  goal_id: z.string(),
  profile_version: z.number(),
  source_user_profile_version: z.number(),
  source_material_cursor: z.string().nullable().optional(),
  status: z.string(),
  payload: z.record(z.string(), z.unknown()).default({}),
  updated_at: z.string(),
});

export type GoalProfileResponse = z.infer<typeof goalProfileResponseSchema>;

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

/** One follow-up the server actually returned. Empty text is not a question. */
export const diagnosticQuestionSchema = z
  .object({
    question_id: z.string().min(1),
    question: z.string().optional(),
    stem: z.string().optional(),
  })
  .transform((item) => ({
    question_id: item.question_id,
    question: (item.question ?? item.stem ?? '').trim(),
  }));

export type DiagnosticQuestion = z.infer<typeof diagnosticQuestionSchema>;

export function followupQuestionText(
  item: { question?: string | null } | null | undefined
): string | null {
  const text = item?.question?.trim() ?? '';
  return text.length > 0 ? text : null;
}

export const diagnosticSessionResponseSchema = z
  .object({
    goal_id: z.string(),
    goal_status: goalStatusSchema,
    answered_count: z.number().int().nonnegative(),
    required_question_count: z.number().int().positive().optional(),
    session_status: z.enum(['in_progress', 'completed']).optional(),
    followup_limit: z.number().int().nonnegative().optional(),
    answer_limit: z.number().int().positive().optional(),
    current_question: diagnosticQuestionSchema.nullable().optional(),
    /** FastAPI diagnostic payload. `stem` is the question text. */
    current_item: diagnosticQuestionSchema.nullable().optional(),
    request_id: z.string().optional().default(''),
  })
  .transform((value) => ({
    goal_id: value.goal_id,
    goal_status: value.goal_status,
    answered_count: value.answered_count,
    required_question_count: value.required_question_count,
    session_status: value.session_status,
    followup_limit: value.followup_limit,
    answer_limit: value.answer_limit ?? value.required_question_count,
    current_question: value.current_question ?? value.current_item ?? null,
    request_id: value.request_id,
  }));

export type DiagnosticSessionResponse = z.infer<
  typeof diagnosticSessionResponseSchema
>;

export const diagnosticAnswerPayloadSchema = z.object({
  kind: z.string(),
  text: z.string().max(2000).nullable().optional(),
});

export const diagnosticAnswerRequestSchema = z.object({
  question_id: z.string(),
  answer: diagnosticAnswerPayloadSchema,
});

export type DiagnosticAnswerRequest = z.infer<
  typeof diagnosticAnswerRequestSchema
>;

export const diagnosticAnswerResponseSchema = z
  .object({
    goal_id: z.string(),
    goal_status: goalStatusSchema,
    question_id: z.string().optional(),
    answered_count: z.number().int().nonnegative(),
    required_question_count: z.number().int().positive().optional(),
    session_status: z.enum(['in_progress', 'completed']).optional(),
    counted: z.boolean().optional(),
    current_question: diagnosticQuestionSchema.nullable().optional(),
    next_question: diagnosticQuestionSchema.nullable().optional(),
    /** FastAPI answer payload. */
    next_item: diagnosticQuestionSchema.nullable().optional(),
    request_id: z.string().optional().default(''),
  })
  .transform((value) => ({
    goal_id: value.goal_id,
    goal_status: value.goal_status,
    question_id: value.question_id,
    answered_count: value.answered_count,
    required_question_count: value.required_question_count,
    session_status: value.session_status,
    counted: value.counted,
    current_question:
      value.current_question ?? value.next_question ?? value.next_item ?? null,
    next_question: value.next_question ?? value.next_item ?? null,
    request_id: value.request_id,
  }));

export type DiagnosticAnswerResponse = z.infer<
  typeof diagnosticAnswerResponseSchema
>;

export function questionAfterAnswer(
  response: DiagnosticAnswerResponse
): DiagnosticQuestion | null {
  if (followupQuestionText(response.current_question)) {
    return response.current_question ?? null;
  }
  if (followupQuestionText(response.next_question)) {
    return response.next_question ?? null;
  }
  return null;
}

/**
 * The answer response does not carry the next stem. Once the follow-up
 * snapshot arrives, its question replaces the one that was just answered.
 * Until then, keep hiding that answered stem so the panel can stream the next.
 */
export function visibleDiagnosticQuestion(input: {
  sessionQuestion?: DiagnosticQuestion | null;
  answer?: DiagnosticAnswerResponse | null;
}): DiagnosticQuestion | null {
  const sessionQuestion = input.sessionQuestion ?? null;
  const sessionText = followupQuestionText(sessionQuestion);
  const answeredId = input.answer?.question_id;
  if (
    sessionQuestion &&
    sessionText &&
    (!input.answer || sessionQuestion.question_id !== answeredId)
  ) {
    return sessionQuestion;
  }
  if (input.answer) {
    return questionAfterAnswer(input.answer);
  }
  return sessionText ? sessionQuestion : null;
}

const diagnosticFinishShape = z.object({
  goal_id: z.string(),
  goal_status: goalStatusSchema,
  request_id: z.string().optional().default(''),
});

/**
 * `POST /diagnostic/finish` is declared as GoalResponse (`id` / `status`).
 * Older callers may still send `goal_id` / `goal_status`.
 */
export const diagnosticFinishResponseSchema = z.union([
  diagnosticFinishShape,
  goalResponseSchema.transform((goal) => ({
    goal_id: goal.id,
    goal_status: goal.status,
    request_id: '',
  })),
]);

export type DiagnosticFinishResponse = z.infer<
  typeof diagnosticFinishResponseSchema
>;

/** Diagnostic intake is at the answer cap (or marked completed). */
export function diagnosticQuotaReached(input: {
  answered_count: number;
  required_question_count?: number | null;
  session_status?: 'in_progress' | 'completed' | null;
  current_question?: DiagnosticQuestion | null;
}): boolean {
  if (input.session_status === 'completed') {
    return true;
  }
  const required = input.required_question_count;
  if (typeof required === 'number' && required > 0) {
    return input.answered_count >= required;
  }
  return false;
}

export const syllabusNodeSchema = z.object({
  node_id: z.string().min(1).max(32),
  order: z.number().int().positive(),
  title: z.string(),
  lesson_script: z.string(),
});

export type SyllabusNode = z.infer<typeof syllabusNodeSchema>;

/** One draft: ordered path, each lesson script, completion project. */
export const syllabusDraftSchema = z.object({
  schema_version: z.string().optional(),
  title: z.string(),
  nodes: z.array(syllabusNodeSchema),
  completion_project: z.string(),
});

export type SyllabusDraft = z.infer<typeof syllabusDraftSchema>;

export const goalDetailSyllabusNodeSchema = z.object({
  node_id: z.string(),
  order: z.number(),
  title: z.string(),
  description: z.string().optional(),
  estimated_minutes: z.number().optional(),
  difficulty: z.string().optional(),
  suggested_learning_time: z.number().optional(),
  knowledge_points: z
    .array(
      z.union([
        z.string(),
        z.object({ name: z.string(), description: z.string() }),
      ])
    )
    .optional(),
  lesson_script: z.string().optional(),
});
export const goalSelfCheckItemSchema = z.object({
  id: z.string(),
  text: z.string(),
  checked: z.boolean(),
  submitted: z.boolean().optional(),
});
export type GoalSelfCheckItem = z.infer<typeof goalSelfCheckItemSchema>;
export const goalDetailResponseSchema = z.object({
  goal: goalResponseSchema.partial({ owner_user_id: true, raw_text: true }),
  syllabus: z
    .object({
      schema_version: z.string().optional(),
      goal: z.string().optional(),
      version: z.number().int(),
      title: z.string().optional(),
      nodes: z.array(goalDetailSyllabusNodeSchema),
      completion_project: z.string().optional(),
    })
    .nullable()
    .optional(),
  generation_status: z.string().nullable().optional(),
  confirmation_summary: z.string().nullable().optional(),
  progress: z.object({
    done: z.number().int().nonnegative(),
    total: z.number().int().nonnegative(),
    percent: z.number().int().min(0).max(100),
  }),
  project: z
    .object({
      passed: z.boolean(),
      status: z.string().optional(),
      project_id: z.string().nullable().optional(),
    })
    .nullable()
    .optional(),
  self_check: z.object({
    items: z.array(goalSelfCheckItemSchema).default([]),
    version: z.number().int().nullable().optional(),
    status: z.string().optional(),
    all_submitted: z.boolean(),
  }),
  learning_records: z.object({
    items: z.array(learningRecordSchema).default([]),
    next_cursor: z.string().nullable().optional(),
  }),
  next_step: z.string().nullable().optional(),
  readonly_reason: z.string().nullable().optional(),
  completion_gate: z
    .object({
      nodes_complete: z.boolean(),
      project_passed: z.boolean(),
      self_check_complete: z.boolean(),
      eligible: z.boolean(),
    })
    .optional(),
  legacy_completion_unverified: z.boolean().optional(),
});
export type GoalDetailResponse = z.infer<typeof goalDetailResponseSchema>;
export const goalLearningRecordsSchema =
  goalDetailResponseSchema.shape.learning_records;
export const goalSelfCheckSchema = goalDetailResponseSchema.shape.self_check;
export const goalClassroomEnterSchema = z.object({
  goal_id: z.string(),
  goal_phase: z.literal('studying'),
  thread_id: z.string(),
  curriculum_version: z.string(),
  business_version: z.number(),
  active_run_id: z.string().nullable(),
  event_head: z.number(),
});

export type PlanDocument = SyllabusDraft;
export const planDocumentSchema = syllabusDraftSchema;

export const planPhaseSchema = z.enum([
  'generating',
  'generation_failed',
  'awaiting_confirmation',
  'active',
]);

export type PlanPhase = z.infer<typeof planPhaseSchema>;

const planViewRawSchema = z.object({
  goal_id: z.string(),
  goal_status: goalStatusSchema,
  phase: planPhaseSchema.optional(),
  plan: syllabusDraftSchema.nullable().optional(),
  confirmable: z.boolean().optional(),
  can_confirm: z.boolean().optional(),
  error_code: z.string().nullable().optional(),
  refine_round: z.number().int().nonnegative().optional(),
  refine_rounds: z.number().int().nonnegative().optional(),
  refine_limit: z.number().int().positive().optional(),
  request_id: z.string().optional().default(''),
  course_version_id: z.string().nullable().optional(),
});

type PlanViewRaw = z.infer<typeof planViewRawSchema>;

function derivePlanPhase(raw: PlanViewRaw): PlanPhase | null {
  if (raw.phase) {
    return raw.phase;
  }
  if (
    raw.goal_status === 'generating' ||
    raw.goal_status === 'generation_failed' ||
    raw.goal_status === 'awaiting_confirmation' ||
    raw.goal_status === 'active'
  ) {
    return raw.goal_status;
  }
  return null;
}

function normalizePlanView(raw: PlanViewRaw) {
  const phase = derivePlanPhase(raw);
  if (!phase) {
    throw new Error('PLAN_PHASE_UNKNOWN');
  }
  const hideDraft = phase === 'generating' || phase === 'generation_failed';
  return {
    goal_id: raw.goal_id,
    goal_status: raw.goal_status,
    phase,
    plan: hideDraft ? null : (raw.plan ?? null),
    confirmable:
      phase === 'awaiting_confirmation'
        ? (raw.confirmable ?? raw.can_confirm ?? false)
        : false,
    error_code: raw.error_code ?? null,
    refine_round: raw.refine_round ?? raw.refine_rounds ?? 0,
    refine_limit: raw.refine_limit ?? 5,
    request_id: raw.request_id,
    course_version_id: raw.course_version_id ?? null,
  };
}

export const planPreviewResponseSchema =
  planViewRawSchema.transform(normalizePlanView);

export type PlanPreviewResponse = z.infer<typeof planPreviewResponseSchema>;

export const planConfirmRequestSchema = z.object({
  course_version_id: z.string().nullable().optional(),
});

export type PlanConfirmRequest = z.infer<typeof planConfirmRequestSchema>;

export const planConfirmResponseSchema = z.object({
  goal_id: z.string(),
  goal_status: goalStatusSchema,
  course_version_id: z.string().nullable().optional(),
  plan: syllabusDraftSchema.nullable().optional(),
  classroom_thread_id: z.string().nullable().optional(),
  request_id: z.string().optional().default(''),
});

export type PlanConfirmResponse = z.infer<typeof planConfirmResponseSchema>;

export const planUpdateRequestSchema = z.object({
  draft: syllabusDraftSchema,
});

export type PlanUpdateRequest = z.infer<typeof planUpdateRequestSchema>;

export const planRefineRequestSchema = z.object({
  message: z.string().min(1).max(4000),
});

export type PlanRefineRequest = z.infer<typeof planRefineRequestSchema>;

export const planRefineResponseSchema = planViewRawSchema
  .extend({
    updated: z.boolean().optional().default(false),
    assistant_message: z.string().optional().default(''),
  })
  .transform((raw) => ({
    ...normalizePlanView(raw),
    updated: raw.updated ?? false,
    assistant_message: raw.assistant_message ?? '',
  }));

export type PlanRefineResponse = z.infer<typeof planRefineResponseSchema>;

/** Mirrors backend SyllabusDraftV1 so confirm stays blocked until the server would accept. */
const LESSON_SCRIPT_MIN = 40;
const COMPLETION_PROJECT_MIN = 20;

export function syllabusIsComplete(
  draft: SyllabusDraft | null | undefined
): boolean {
  if (!draft) {
    return false;
  }
  if (!draft.title.trim()) {
    return false;
  }
  if (draft.nodes.length < 1 || draft.nodes.length > 6) {
    return false;
  }
  const orders = draft.nodes.map((node) => node.order);
  if (orders.some((order, index) => order !== index + 1)) {
    return false;
  }
  const ids = draft.nodes.map((node) => node.node_id);
  if (new Set(ids).size !== ids.length) {
    return false;
  }
  if (
    draft.nodes.some(
      (node) =>
        !node.title.trim() ||
        node.lesson_script.trim().length < LESSON_SCRIPT_MIN
    )
  ) {
    return false;
  }
  return draft.completion_project.trim().length >= COMPLETION_PROJECT_MIN;
}

/** Shape the draft for PUT so confirm can pass SyllabusDraftV1. */
export function syllabusDraftForPut(draft: SyllabusDraft): PlanUpdateRequest {
  return {
    draft: {
      schema_version: 'SyllabusDraftV1',
      title: draft.title.trim(),
      nodes: reindexNodes(
        draft.nodes.map((node) => ({
          ...node,
          title: node.title.trim(),
          lesson_script: node.lesson_script.trim(),
        }))
      ),
      completion_project: draft.completion_project.trim(),
    },
  };
}

/** Confirm page only when the server says this draft is still confirmable. */
export function canShowConfirmPage(view: {
  phase: PlanPhase;
  plan: SyllabusDraft | null;
}): boolean {
  return view.phase === 'awaiting_confirmation' && view.plan != null;
}

export function reindexNodes(nodes: SyllabusNode[]): SyllabusNode[] {
  return nodes.map((node, index) => ({ ...node, order: index + 1 }));
}

export function nextNodeId(nodes: SyllabusNode[]): string {
  const used = new Set(nodes.map((node) => node.node_id));
  for (let index = 1; index <= 32; index += 1) {
    const id = `n${index}`;
    if (!used.has(id)) {
      return id;
    }
  }
  return `n${Date.now().toString(36).slice(-6)}`;
}

export function syllabusFromUnknown(value: unknown): SyllabusDraft | null {
  const direct = syllabusDraftSchema.safeParse(value);
  if (direct.success) {
    return direct.data;
  }
  if (value && typeof value === 'object' && 'plan' in value) {
    const nested = syllabusDraftSchema.safeParse(
      (value as { plan?: unknown }).plan
    );
    if (nested.success) {
      return nested.data;
    }
  }
  return null;
}

export function lessonScriptForNode(
  draft: SyllabusDraft | null | undefined,
  nodeId: string | null | undefined
): { title: string; lesson_script: string } | null {
  if (!draft || !nodeId) {
    return null;
  }
  const node = draft.nodes.find((item) => item.node_id === nodeId);
  const script = node?.lesson_script.trim() ?? '';
  if (!node || !script) {
    return null;
  }
  return { title: node.title, lesson_script: script };
}

/** UI phase derived from goal.status. Clarifying and plan_ready are not confirmable. */
export type GoalUiPhase =
  | 'diagnostic'
  | 'generating'
  | 'generation_failed'
  | 'confirm'
  | 'active'
  | 'other';

export function goalUiPhase(status: GoalStatus): GoalUiPhase {
  switch (status) {
    case 'diagnosing':
      return 'diagnostic';
    case 'generating':
      return 'generating';
    case 'generation_failed':
      return 'generation_failed';
    case 'awaiting_confirmation':
      return 'confirm';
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
