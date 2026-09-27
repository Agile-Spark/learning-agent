import { apiFetch, type ApiFetchOptions } from '@/lib/api/client';
import { apiStream, type StreamHandlers } from '@/lib/api/stream';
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
  type GoalCreateRequest,
  type GoalDeletionResponse,
  goalDeletionResponseSchema,
  type GoalListResponse,
  goalListResponseSchema,
  type GoalProfileResponse,
  goalProfileResponseSchema,
  goalResponseSchema,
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
  options: ApiFetchOptions = {}
): Promise<GoalListResponse> {
  return apiFetch(`${BASE}/goals`, goalListResponseSchema, options);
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
