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
  postDevLogin,
  postLogout,
  postProfileChatTurn,
  postProfileRegenerate,
  putProfileRole,
} from '@/lib/api/me';
import {
  learningAgentDevtools,
  type LearningAgentEventMap,
} from '@/lib/devtools/event-client';
import { queryKeys } from '@/lib/query/keys';
import {
  classroomBootstrapQueryOptions,
  classroomThreadQueryOptions,
  diagnosticQueryOptions,
  goalQueryOptions,
  goalsListQueryOptions,
  meQueryOptions,
  planQueryOptions,
  pointsQueryOptions,
  profileQueryOptions,
} from '@/lib/query/options';
import type { ClassroomTurnRequest } from '@/lib/schemas/classroom';
import type {
  DiagnosticAnswerRequest,
  GoalClarifyRequest,
  GoalCreateRequest,
  PlanConfirmRequest,
  PlanReviseRequest,
} from '@/lib/schemas/goals';
import type { DevLoginRequest } from '@/lib/schemas/me';
import type { ProfileRolePut } from '@/lib/schemas/profile';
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

export function useDevLoginMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: DevLoginRequest = {}) => postDevLogin(body),
    onSuccess: async () => {
      emitRuntimeAction('dev-login');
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
