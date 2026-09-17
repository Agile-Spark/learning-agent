import { apiFetch, type ApiFetchOptions } from '@/lib/api/client';
import {
  type ProjectResponse,
  projectResponseSchema,
  type ProjectStageSubmitRequest,
  type ProjectStageSubmitResponse,
  projectStageSubmitResponseSchema,
} from '@/lib/schemas/project';

const BASE = '/api/backend';

export async function getGoalProject(
  goalId: string,
  options: ApiFetchOptions = {}
): Promise<ProjectResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/project`,
    projectResponseSchema,
    options
  );
}

export async function submitProjectStage(
  goalId: string,
  stageId: string,
  body: ProjectStageSubmitRequest,
  options: ApiFetchOptions = {}
): Promise<ProjectStageSubmitResponse> {
  return apiFetch(
    `${BASE}/goals/${encodeURIComponent(goalId)}/project/stages/${encodeURIComponent(stageId)}/submit`,
    projectStageSubmitResponseSchema,
    {
      ...options,
      method: 'POST',
      body,
    }
  );
}
