'use client';

import {
  acceptClassroomV2Run,
  cancelClassroomV2Run,
  createClassroomV2Thread,
  decideClassroomV2Approval,
  getClassroomV2Approval,
  getClassroomV2Snapshot,
  listClassroomV2Messages,
} from '@/lib/api/classroom-v2';
import { queryKeys } from '@/lib/query/keys';
import { shouldRetryQuery } from '@/lib/query/retry';
import type { ClassroomV2AcceptRunRequest } from '@/lib/schemas/classroom-v2';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

export function useClassroomV2Thread(
  goalId: string,
  curriculumVersion: string | null | undefined,
  enabled: boolean
) {
  return useQuery({
    queryKey: queryKeys.classroomBootstrap(goalId),
    queryFn: ({ signal }) =>
      createClassroomV2Thread(
        { goal_id: goalId, curriculum_version: curriculumVersion! },
        { signal }
      ),
    enabled: enabled && Boolean(goalId && curriculumVersion),
    retry: shouldRetryQuery,
    staleTime: Number.POSITIVE_INFINITY,
  });
}

export function useClassroomV2Snapshot(threadId: string | null) {
  return useQuery({
    queryKey: queryKeys.classroomThread(threadId ?? ''),
    queryFn: ({ signal }) => getClassroomV2Snapshot(threadId!, { signal }),
    enabled: Boolean(threadId),
    retry: shouldRetryQuery,
    refetchInterval: (query) => (query.state.data?.active_run ? 2_000 : 10_000),
    refetchIntervalInBackground: true,
  });
}

export function useClassroomV2Messages(threadId: string | null) {
  return useQuery({
    queryKey: queryKeys.classroomHistory(threadId ?? ''),
    queryFn: ({ signal }) =>
      listClassroomV2Messages(threadId!, { limit: 100, signal }),
    enabled: Boolean(threadId),
    retry: shouldRetryQuery,
    refetchOnMount: 'always',
  });
}

export function useClassroomV2AcceptRun(threadId: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      body,
      idempotencyKey,
    }: {
      body: ClassroomV2AcceptRunRequest;
      idempotencyKey: string;
    }) =>
      acceptClassroomV2Run(threadId!, body, {
        headers: { 'Idempotency-Key': idempotencyKey },
        signal: AbortSignal.timeout(15_000),
      }),
    onSettled: async () => {
      if (threadId) {
        await Promise.all([
          queryClient.invalidateQueries({
            queryKey: queryKeys.classroomThread(threadId),
          }),
          queryClient.invalidateQueries({
            queryKey: queryKeys.classroomHistory(threadId),
          }),
        ]);
      }
    },
  });
}

export function useClassroomV2CancelRun(threadId: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (runId: string) =>
      cancelClassroomV2Run(runId, { signal: AbortSignal.timeout(15_000) }),
    onSettled: async () => {
      if (threadId) {
        await queryClient.invalidateQueries({
          queryKey: queryKeys.classroomThread(threadId),
        });
      }
    },
  });
}

export function useClassroomV2Approval(
  runId: string | null,
  approvalId: string | null
) {
  return useQuery({
    queryKey: ['classroom-v2-approval', runId ?? '', approvalId ?? ''],
    queryFn: ({ signal }) =>
      getClassroomV2Approval(runId!, approvalId!, { signal }),
    enabled: Boolean(runId && approvalId),
    retry: shouldRetryQuery,
    refetchInterval: 30_000,
  });
}

export function useClassroomV2ApprovalDecision(
  threadId: string | null,
  runId: string | null,
  approvalId: string | null
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      decision,
      expectedVersion,
    }: {
      decision: 'approve' | 'reject';
      expectedVersion: number;
    }) =>
      decideClassroomV2Approval(
        runId!,
        approvalId!,
        { decision, expected_version: expectedVersion },
        { signal: AbortSignal.timeout(15_000) }
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(
        ['classroom-v2-approval', runId ?? '', approvalId ?? ''],
        data
      );
    },
    onSettled: async () => {
      if (threadId) {
        await Promise.all([
          queryClient.invalidateQueries({
            queryKey: queryKeys.classroomThread(threadId),
          }),
          queryClient.invalidateQueries({
            queryKey: queryKeys.classroomHistory(threadId),
          }),
        ]);
      }
    },
  });
}
