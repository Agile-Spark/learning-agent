'use client';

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
  meQueryOptions,
  pointsQueryOptions,
  profileQueryOptions,
} from '@/lib/query/options';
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
