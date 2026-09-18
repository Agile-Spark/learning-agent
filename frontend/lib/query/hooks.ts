'use client';

import { requestClassroomHelp, submitClassroomTurn } from '@/lib/api/classroom';
import {
  clarifyGoal,
  confirmPlan,
  createGoal,
  revisePlan,
  submitDiagnosticAnswer,
} from '@/lib/api/goals';
import {
  postLogin,
  postLogout,
  postProfileChatTurn,
  postProfileConfirm,
  postProfileRegenerate,
  postRegister,
  putProfileRole,
} from '@/lib/api/me';
import {
  createPractice,
  pollPracticeRunUntilTerminal,
  putPracticeCode,
  submitPracticeRun,
} from '@/lib/api/practices';
import { submitProjectStage } from '@/lib/api/project';
import {
  learningAgentDevtools,
  type LearningAgentEventMap,
} from '@/lib/devtools/event-client';
import { queryKeys } from '@/lib/query/keys';
import {
  badgesQueryOptions,
  classroomBootstrapQueryOptions,
  classroomHistoryQueryOptions,
  classroomThreadQueryOptions,
  diagnosticQueryOptions,
  goalQueryOptions,
  goalsListQueryOptions,
  meQueryOptions,
  planQueryOptions,
  pointsQueryOptions,
  practiceQueryOptions,
  practicesListQueryOptions,
  profileQueryOptions,
  projectQueryOptions,
} from '@/lib/query/options';
import type { ClassroomTurnRequest } from '@/lib/schemas/classroom';
import type {
  DiagnosticAnswerRequest,
  GoalClarifyRequest,
  GoalCreateRequest,
  PlanConfirmRequest,
  PlanReviseRequest,
} from '@/lib/schemas/goals';
import type { LoginRequest, RegisterRequest } from '@/lib/schemas/me';
import type {
  PracticeCodePutRequest,
  PracticeCreateRequest,
  PracticeRunRequest,
} from '@/lib/schemas/practices';
import type {
  ProfileConfirmRequest,
  ProfileRolePut,
} from '@/lib/schemas/profile';
import type { ProjectStageSubmitRequest } from '@/lib/schemas/project';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

function emitRuntimeAction(
  action: LearningAgentEventMap['runtime-action']['action']
) {
  learningAgentDevtools.emit('runtime-action', {
    action,
    at: new Date().toISOString(),
  });
}

async function invalidateGoalCaches(
  queryClient: ReturnType<typeof useQueryClient>,
  goalId: string,
  options: { includeDiagnostic?: boolean } = {}
) {
  const includeDiagnostic = options.includeDiagnostic ?? true;
  const tasks = [
    queryClient.invalidateQueries({ queryKey: queryKeys.goals }),
    queryClient.invalidateQueries({ queryKey: queryKeys.goal(goalId) }),
    queryClient.invalidateQueries({ queryKey: queryKeys.plan(goalId) }),
  ];
  if (includeDiagnostic) {
    tasks.push(
      queryClient.invalidateQueries({ queryKey: queryKeys.diagnostic(goalId) })
    );
  }
  await Promise.all(tasks);
}

export function useMeQuery() {
  return useQuery(meQueryOptions());
}

export function useProfileQuery(enabled: boolean) {
  return useQuery({
    ...profileQueryOptions(),
    enabled,
  });
}

export function usePointsQuery(enabled: boolean) {
  return useQuery({
    ...pointsQueryOptions(),
    enabled,
  });
}

export function useBadgesQuery(enabled: boolean) {
  return useQuery({
    ...badgesQueryOptions(),
    enabled,
  });
}

export function useGoalsListQuery(enabled: boolean) {
  return useQuery({
    ...goalsListQueryOptions(),
    enabled,
  });
}

export function useGoalQuery(goalId: string, enabled = true) {
  return useQuery({
    ...goalQueryOptions(goalId),
    enabled: enabled && Boolean(goalId),
  });
}

export function useDiagnosticQuery(goalId: string, enabled: boolean) {
  return useQuery({
    ...diagnosticQueryOptions(goalId),
    enabled: enabled && Boolean(goalId),
  });
}

export function usePlanQuery(goalId: string, enabled: boolean) {
  return useQuery({
    ...planQueryOptions(goalId),
    enabled: enabled && Boolean(goalId),
  });
}

export function useProjectQuery(goalId: string, enabled: boolean) {
  return useQuery({
    ...projectQueryOptions(goalId),
    enabled: enabled && Boolean(goalId),
  });
}

export function useRegisterMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: RegisterRequest) => postRegister(body),
    onSuccess: async (me) => {
      emitRuntimeAction('register');
      queryClient.setQueryData(queryKeys.me, me);
      await queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });
}

export function useLoginMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: LoginRequest) => postLogin(body),
    onSuccess: async (me) => {
      emitRuntimeAction('login');
      queryClient.setQueryData(queryKeys.me, me);
      await queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });
}

export function useLogoutMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => postLogout(),
    onSuccess: () => {
      emitRuntimeAction('logout');
      queryClient.removeQueries({ queryKey: queryKeys.me });
      queryClient.removeQueries({ queryKey: queryKeys.goals });
      queryClient.removeQueries({ queryKey: queryKeys.practices });
      queryClient.removeQueries({ queryKey: ['classroom'] });
    },
  });
}
export function usePutProfileRoleMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ProfileRolePut) => putProfileRole(body),
    onSuccess: (profile) => {
      emitRuntimeAction('profile-role');
      queryClient.setQueryData(queryKeys.profile, profile);
    },
  });
}

export function useProfileChatMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (message: string) => postProfileChatTurn(message),
    onSuccess: (res) => {
      emitRuntimeAction('profile-chat');
      queryClient.setQueryData(queryKeys.profile, res.profile);
    },
  });
}

export function useProfileRegenerateMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => postProfileRegenerate(),
    onSuccess: (res) => {
      emitRuntimeAction('profile-regenerate');
      queryClient.setQueryData(queryKeys.profile, res.profile);
    },
  });
}

export function useProfileConfirmMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ProfileConfirmRequest = {}) => postProfileConfirm(body),
    onSuccess: (res) => {
      emitRuntimeAction('profile-confirm');
      queryClient.setQueryData(queryKeys.profile, res.profile);
    },
  });
}

export function useCreateGoalMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: GoalCreateRequest) => createGoal(body),
    onSuccess: async (goal) => {
      emitRuntimeAction('goal-create');
      queryClient.setQueryData(queryKeys.goal(goal.id), goal);
      await queryClient.invalidateQueries({ queryKey: queryKeys.goals });
    },
  });
}

export function useClarifyGoalMutation(goalId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: GoalClarifyRequest) => clarifyGoal(goalId, body),
    onSuccess: async (res) => {
      emitRuntimeAction('goal-clarify');
      queryClient.setQueryData(queryKeys.goal(goalId), res.goal);
      await queryClient.invalidateQueries({ queryKey: queryKeys.goals });
    },
  });
}

export function useSubmitDiagnosticAnswerMutation(goalId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: DiagnosticAnswerRequest) =>
      submitDiagnosticAnswer(goalId, body),
    onSuccess: async (res) => {
      emitRuntimeAction('goal-diagnostic-answer');
      if (res.goal_status === 'plan_ready') {
        // DEF-T24-01: drop diagnostic first and bump goal status so the
        // query stays disabled — never re-GET /diagnostic after completion (422).
        queryClient.removeQueries({
          queryKey: queryKeys.diagnostic(goalId),
        });
        queryClient.setQueryData(queryKeys.goal(goalId), (prev) => {
          if (!prev || typeof prev !== 'object') {
            return prev;
          }
          return { ...prev, status: 'plan_ready' as const };
        });
        await invalidateGoalCaches(queryClient, goalId, {
          includeDiagnostic: false,
        });
        return;
      }
      await invalidateGoalCaches(queryClient, goalId);
    },
  });
}

export function useConfirmPlanMutation(goalId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: PlanConfirmRequest) => confirmPlan(goalId, body),
    onSuccess: async () => {
      emitRuntimeAction('goal-plan-confirm');
      queryClient.removeQueries({ queryKey: queryKeys.diagnostic(goalId) });
      await invalidateGoalCaches(queryClient, goalId, {
        includeDiagnostic: false,
      });
    },
  });
}

export function useRevisePlanMutation(goalId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: PlanReviseRequest = {}) => revisePlan(goalId, body),
    onSuccess: async () => {
      emitRuntimeAction('goal-plan-revise');
      await invalidateGoalCaches(queryClient, goalId, {
        includeDiagnostic: false,
      });
    },
  });
}

export function useClassroomBootstrapQuery(goalId: string, enabled: boolean) {
  return useQuery({
    ...classroomBootstrapQueryOptions(goalId),
    enabled: enabled && Boolean(goalId),
  });
}

export function useClassroomThreadQuery(
  threadId: string | null,
  enabled: boolean
) {
  return useQuery({
    ...classroomThreadQueryOptions(threadId ?? ''),
    enabled: enabled && Boolean(threadId),
  });
}

export function useClassroomHistoryQuery(
  threadId: string | null,
  enabled: boolean
) {
  return useQuery({
    ...classroomHistoryQueryOptions(threadId ?? ''),
    enabled: enabled && Boolean(threadId),
  });
}

export function useClassroomTurnMutation(threadId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ClassroomTurnRequest) =>
      submitClassroomTurn(threadId, body),
    onSuccess: async (res) => {
      emitRuntimeAction('classroom-turn');
      queryClient.setQueryData(
        queryKeys.classroomThread(res.thread_id),
        (prev: unknown) => {
          if (!prev || typeof prev !== 'object') {
            return prev;
          }
          return {
            ...prev,
            phase: res.phase,
            current_node_id: res.current_node_id,
            checkpoint_ref: res.checkpoint_ref,
            intensity: res.decision.intensity,
            dial: res.decision.dial,
            script_level: res.decision.script_level,
          };
        }
      );
      await queryClient.invalidateQueries({
        queryKey: queryKeys.classroomThread(res.thread_id),
      });
    },
  });
}

export function useClassroomHelpMutation(threadId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => requestClassroomHelp(threadId),
    onSuccess: async (res) => {
      emitRuntimeAction('classroom-help');
      queryClient.setQueryData(
        queryKeys.classroomThread(res.thread_id),
        (prev: unknown) => {
          if (!prev || typeof prev !== 'object') {
            return prev;
          }
          return {
            ...prev,
            phase: res.phase,
            intensity: res.intensity,
            dial: res.dial,
            script_level: res.script_level,
            help_pending_retest: res.help_pending_retest,
            checkpoint_ref: res.checkpoint_ref,
          };
        }
      );
      await queryClient.invalidateQueries({
        queryKey: queryKeys.classroomThread(res.thread_id),
      });
    },
  });
}

export function usePracticesListQuery(enabled: boolean) {
  return useQuery({
    ...practicesListQueryOptions(),
    enabled,
  });
}

export function usePracticeQuery(practiceId: string, enabled = true) {
  return useQuery({
    ...practiceQueryOptions(practiceId),
    enabled: enabled && Boolean(practiceId),
  });
}

export function useCreatePracticeMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: PracticeCreateRequest) => createPractice(body),
    onSuccess: async (practice) => {
      emitRuntimeAction('practice-create');
      queryClient.setQueryData(queryKeys.practice(practice.id), practice);
      await queryClient.invalidateQueries({ queryKey: queryKeys.practices });
    },
  });
}

export function usePutPracticeCodeMutation(practiceId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: PracticeCodePutRequest) =>
      putPracticeCode(practiceId, body),
    onSuccess: async (snapshot) => {
      emitRuntimeAction('practice-save-code');
      queryClient.setQueryData(queryKeys.practice(practiceId), (prev) => {
        if (!prev || typeof prev !== 'object') {
          return prev;
        }
        return {
          ...prev,
          latest_snapshot_id: snapshot.id,
          language: snapshot.language,
        };
      });
      await queryClient.invalidateQueries({
        queryKey: queryKeys.practice(practiceId),
      });
      await queryClient.invalidateQueries({ queryKey: queryKeys.practices });
    },
  });
}

export type SubmitAndPollRunInput = {
  body?: PracticeRunRequest;
  signal?: AbortSignal;
};

/**
 * POST .../runs (202) then poll GET until terminal status.
 */
export function useSubmitPracticeRunMutation(practiceId: string) {
  return useMutation({
    mutationFn: async ({ body = {}, signal }: SubmitAndPollRunInput = {}) => {
      const accepted = await submitPracticeRun(practiceId, body, { signal });
      if (
        accepted.status === 'succeeded' ||
        accepted.status === 'failed' ||
        accepted.status === 'timeout' ||
        accepted.status === 'unknown'
      ) {
        return accepted;
      }
      return pollPracticeRunUntilTerminal(practiceId, accepted.id, {
        signal,
        intervalMs: 400,
        maxAttempts: 40,
      });
    },
    onSuccess: () => {
      emitRuntimeAction('practice-run');
    },
  });
}

export type SubmitProjectStageInput = {
  stageId: string;
  body: ProjectStageSubmitRequest;
};

export function useSubmitProjectStageMutation(goalId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ stageId, body }: SubmitProjectStageInput) =>
      submitProjectStage(goalId, stageId, body),
    onSuccess: async (res) => {
      emitRuntimeAction('project-stage-submit');
      queryClient.setQueryData(queryKeys.project(goalId), {
        project_id: res.project_id,
        goal_id: res.goal_id,
        course_version_id: res.course_version_id,
        theme: res.theme,
        title: res.title,
        completion_project: res.completion_project,
        status: res.status,
        progress: res.progress,
        stages: res.stages,
        created_at: res.created_at,
        updated_at: res.updated_at,
        completed_at: res.completed_at,
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.project(goalId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.badges }),
      ]);
    },
  });
}
