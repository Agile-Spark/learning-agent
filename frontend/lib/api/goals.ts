import { apiFetch, type ApiFetchOptions } from '@/lib/api/client';
import {
  type DiagnosticAnswerRequest,
  type DiagnosticAnswerResponse,
  diagnosticAnswerResponseSchema,
  type DiagnosticSessionResponse,
  diagnosticSessionResponseSchema,
  type Goal,
  type GoalClarifyRequest,
  type GoalClarifyResponse,
  goalClarifyResponseSchema,
  type GoalCreateRequest,
  type GoalListResponse,
  goalListResponseSchema,
  goalResponseSchema,
  type PlanConfirmRequest,
  type PlanConfirmResponse,
  planConfirmResponseSchema,
  type PlanPreviewResponse,
  planPreviewResponseSchema,
  type PlanReviseRequest,
  type PlanReviseResponse,
  planReviseResponseSchema,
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

export async function revisePlan(
  goalId: string,
  body: PlanReviseRequest = {},
  options: ApiFetchOptions = {}
): Promise<PlanReviseResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/plan/revise`,
    planReviseResponseSchema,
    {
      ...options,
      method: 'POST',
      body,
    }
  );
}
