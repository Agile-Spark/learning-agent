import { apiFetch, type ApiFetchOptions } from '@/lib/api/client';
import { apiStream, type StreamHandlers } from '@/lib/api/stream';
import {
  type GoalConversationAccepted,
  goalConversationAcceptedSchema,
  type GoalCreationSession,
  goalCreationSessionSchema,
  type GoalSyllabusConfirm,
  goalSyllabusConfirmSchema,
  type GoalTopicCompletionAccepted,
  goalTopicCompletionAcceptedSchema,
} from '@/lib/schemas/goal-creation';
import {
  type DiagnosticAnswerRequest,
  type DiagnosticAnswerResponse,
  diagnosticAnswerResponseSchema,
  type DiagnosticFinishResponse,
  diagnosticFinishResponseSchema,
  type DiagnosticSessionResponse,
  diagnosticSessionResponseSchema,
  type Goal,
  type GoalClarifyRequest,
  type GoalClarifyResponse,
  goalClarifyResponseSchema,
  goalClassroomEnterSchema,
  type GoalCreateRequest,
  type GoalDeletionResponse,
  goalDeletionResponseSchema,
  type GoalDetailResponse,
  goalDetailResponseSchema,
  goalLearningRecordsSchema,
  type GoalListResponse,
  goalListResponseSchema,
  type GoalListSort,
  type GoalPhase,
  type GoalProfileResponse,
  goalProfileResponseSchema,
  goalResponseSchema,
  goalSelfCheckSchema,
  learningRecordFeedbackSchema,
  type PlanConfirmRequest,
  type PlanConfirmResponse,
  planConfirmResponseSchema,
  type PlanPreviewResponse,
  planPreviewResponseSchema,
  type PlanRefineRequest,
  type PlanRefineResponse,
  planRefineResponseSchema,
  type PlanUpdateRequest,
} from '@/lib/schemas/goals';

const BASE = '/api/backend';

export async function listGoals(
  options: ApiFetchOptions & {
    status?: GoalPhase;
    sort?: GoalListSort;
    limit?: number;
    cursor?: string | null;
  } = {}
): Promise<GoalListResponse> {
  const { status, sort, limit, cursor, ...fetchOptions } = options;
  const query = new URLSearchParams();
  if (status) query.set('status', status);
  if (sort) query.set('sort', sort);
  if (limit) query.set('limit', String(limit));
  if (cursor) query.set('cursor', cursor);
  return apiFetch(
    `${BASE}/goals${query.size ? `?${query}` : ''}`,
    goalListResponseSchema,
    fetchOptions
  );
}

export async function getGoalDetail(
  goalId: string,
  options: ApiFetchOptions & { cursor?: string | null; limit?: number } = {}
): Promise<GoalDetailResponse> {
  const { cursor, limit, ...fetchOptions } = options;
  const query = new URLSearchParams();
  if (cursor) query.set('before_record_id', cursor);
  if (limit) query.set('limit', String(limit));
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/detail${query.size ? `?${query}` : ''}`,
    goalDetailResponseSchema,
    fetchOptions
  );
}

export async function saveGoalSelfCheck(
  goalId: string,
  expectedVersion: number,
  checkedItemIds: string[],
  submit: boolean,
  options: ApiFetchOptions = {}
) {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/self-check`,
    goalSelfCheckSchema,
    {
      ...options,
      method: 'PUT',
      body: {
        expected_version: expectedVersion,
        checked_item_ids: checkedItemIds,
        submit,
      },
    }
  );
}

export async function retryGoalFeedback(
  goalId: string,
  eventId: string,
  options: ApiFetchOptions = {}
) {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/feedback/${encodeURIComponent(eventId)}`,
    learningRecordFeedbackSchema,
    { ...options, method: 'POST', body: {} }
  );
}

export async function createGoal(
  body: GoalCreateRequest,
  options: ApiFetchOptions = {}
): Promise<Goal> {
  return apiFetch(`${BASE}/goals`, goalResponseSchema, {
    ...options,
    method: 'POST',
    body,
  });
}

export async function getGoal(
  goalId: string,
  options: ApiFetchOptions = {}
): Promise<Goal> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}`,
    goalResponseSchema,
    options
  );
}

export async function getGoalCreationSession(
  goalId: string,
  options: ApiFetchOptions & { beforeSeq?: number } = {}
): Promise<GoalCreationSession> {
  const { beforeSeq, ...fetchOptions } = options;
  const query = beforeSeq ? `?before_seq=${beforeSeq}` : '';
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/creation-session${query}`,
    goalCreationSessionSchema,
    fetchOptions
  );
}

export async function saveGoalComposer(
  goalId: string,
  composer: string,
  expectedRevision: number,
  options: ApiFetchOptions = {}
): Promise<GoalCreationSession> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/creation-session/composer`,
    goalCreationSessionSchema,
    {
      ...options,
      method: 'PUT',
      body: { composer, expected_revision: expectedRevision },
    }
  );
}

export async function submitGoalConversationTurn(
  goalId: string,
  kind: 'clarification' | 'outline_adjustment',
  content: string,
  options: ApiFetchOptions = {}
): Promise<GoalConversationAccepted> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/conversation/turns`,
    goalConversationAcceptedSchema,
    { ...options, method: 'POST', body: { kind, content } }
  );
}

export async function completeGoalTopic(
  goalId: string,
  content: string,
  options: ApiFetchOptions = {}
): Promise<GoalTopicCompletionAccepted> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/conversation/topic-completion`,
    goalTopicCompletionAcceptedSchema,
    { ...options, method: 'POST', body: { content } }
  );
}

export async function generateGoalSyllabus(
  goalId: string,
  regenerate: boolean,
  options: ApiFetchOptions & { retryOfRequestId?: string | null } = {}
): Promise<GoalConversationAccepted> {
  const { retryOfRequestId, ...fetchOptions } = options;
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/syllabus/${regenerate ? 'regenerate' : 'generate'}`,
    goalConversationAcceptedSchema,
    {
      ...fetchOptions,
      method: 'POST',
      body: retryOfRequestId ? { retry_of_request_id: retryOfRequestId } : {},
    }
  );
}

export async function confirmGoalSyllabus(
  goalId: string,
  expectedVersion: number,
  options: ApiFetchOptions = {}
): Promise<GoalSyllabusConfirm> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/syllabus/confirm`,
    goalSyllabusConfirmSchema,
    { ...options, method: 'POST', body: { expected_version: expectedVersion } }
  );
}

export async function getGoalProfile(
  goalId: string,
  options: ApiFetchOptions = {}
): Promise<GoalProfileResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/profile`,
    goalProfileResponseSchema,
    options
  );
}

export async function deleteGoal(
  goalId: string,
  options: ApiFetchOptions = {}
): Promise<GoalDeletionResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}`,
    goalDeletionResponseSchema,
    { ...options, method: 'DELETE', body: {} }
  );
}

export async function clarifyGoal(
  goalId: string,
  body: GoalClarifyRequest,
  options: ApiFetchOptions = {}
): Promise<GoalClarifyResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/clarify`,
    goalClarifyResponseSchema,
    {
      ...options,
      method: 'POST',
      body,
    }
  );
}

export async function getDiagnostic(
  goalId: string,
  options: ApiFetchOptions = {}
): Promise<DiagnosticSessionResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/diagnostic`,
    diagnosticSessionResponseSchema,
    options
  );
}

export async function submitDiagnosticAnswer(
  goalId: string,
  body: DiagnosticAnswerRequest,
  options: ApiFetchOptions = {}
): Promise<DiagnosticAnswerResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/diagnostic/answers`,
    diagnosticAnswerResponseSchema,
    {
      ...options,
      method: 'POST',
      body,
    }
  );
}

export async function postDiagnosticFollowup(
  goalId: string,
  options: ApiFetchOptions & StreamHandlers = {}
): Promise<DiagnosticSessionResponse> {
  return apiStream(
    `${BASE}/goals/${encodeURIComponent(goalId)}/diagnostic/followups`,
    diagnosticSessionResponseSchema,
    {
      ...options,
      method: 'POST',
      body: {},
    }
  );
}

export async function finishDiagnostic(
  goalId: string,
  options: ApiFetchOptions & StreamHandlers = {}
): Promise<DiagnosticFinishResponse> {
  return apiStream(
    `${BASE}/goals/${encodeURIComponent(goalId)}/diagnostic/finish`,
    diagnosticFinishResponseSchema,
    {
      ...options,
      method: 'POST',
      body: {},
    }
  );
}

export async function getPlan(
  goalId: string,
  options: ApiFetchOptions = {}
): Promise<PlanPreviewResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/plan`,
    planPreviewResponseSchema,
    options
  );
}

export async function confirmPlan(
  goalId: string,
  body: PlanConfirmRequest,
  options: ApiFetchOptions = {}
): Promise<PlanConfirmResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/plan/confirm`,
    planConfirmResponseSchema,
    {
      ...options,
      method: 'POST',
      body,
    }
  );
}

export async function updatePlan(
  goalId: string,
  body: PlanUpdateRequest,
  options: ApiFetchOptions = {}
): Promise<PlanPreviewResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/plan`,
    planPreviewResponseSchema,
    {
      ...options,
      method: 'PUT',
      body,
    }
  );
}

export async function refinePlan(
  goalId: string,
  body: PlanRefineRequest,
  options: ApiFetchOptions & StreamHandlers = {}
): Promise<PlanRefineResponse> {
  return apiStream(
    `${BASE}/goals/${encodeURIComponent(goalId)}/plan/refine`,
    planRefineResponseSchema,
    {
      ...options,
      method: 'POST',
      body,
    }
  );
}

export async function abandonPlan(
  goalId: string,
  options: ApiFetchOptions & StreamHandlers = {}
): Promise<PlanPreviewResponse> {
  return apiStream(
    `${BASE}/goals/${encodeURIComponent(goalId)}/plan/abandon`,
    planPreviewResponseSchema,
    {
      ...options,
      method: 'POST',
      body: {},
    }
  );
}

export async function retryPlan(
  goalId: string,
  options: ApiFetchOptions & StreamHandlers = {}
): Promise<PlanPreviewResponse> {
  return apiStream(
    `${BASE}/goals/${encodeURIComponent(goalId)}/plan/retry`,
    planPreviewResponseSchema,
    {
      ...options,
      method: 'POST',
      body: {},
    }
  );
}

export async function generateGoalSelfCheck(
  goalId: string,
  options: ApiFetchOptions = {}
) {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/self-check/generate`,
    goalSelfCheckSchema,
    { ...options, method: 'POST', body: {} }
  );
}
export async function enterGoalClassroom(
  goalId: string,
  options: ApiFetchOptions = {}
) {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/classroom/enter`,
    goalClassroomEnterSchema,
    { ...options, method: 'POST', body: {} }
  );
}
export async function getGoalLearningRecords(
  goalId: string,
  cursor?: string | null,
  options: ApiFetchOptions = {}
) {
  const query = new URLSearchParams({ limit: '20' });
  if (cursor) query.set('before_record_id', cursor);
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/learning-records?${query}`,
    goalLearningRecordsSchema,
    options
  );
}
export async function archiveGoal(
  goalId: string,
  options: ApiFetchOptions = {}
): Promise<Goal> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/archive`,
    goalResponseSchema,
    { ...options, method: 'POST', body: {} }
  );
}
