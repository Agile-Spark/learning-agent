import {
  createClassroomThread,
  getClassroomHistory,
  getClassroomThread,
} from '@/lib/api/classroom';
import { getDiagnostic, getGoal, getPlan, listGoals } from '@/lib/api/goals';
import { getBadges, getMe, getPoints, getProfile } from '@/lib/api/me';
import {
  getPractice,
  listMyPractices,
  listPracticeSnapshots,
} from '@/lib/api/practices';
import { getGoalProject } from '@/lib/api/project';
import { checkHealth } from '@/lib/health';
import { queryKeys } from '@/lib/query/keys';
import { shouldRetryQuery } from '@/lib/query/retry';
import { queryOptions } from '@tanstack/react-query';

type CookieOpts = { cookie?: string };

/** Idempotent create-thread bootstrap (only when goal is active). */
export function classroomBootstrapQueryOptions(
  goalId: string,
  { cookie }: CookieOpts = {}
) {
  return queryOptions({
    queryKey: queryKeys.classroomBootstrap(goalId),
    queryFn: ({ signal }) => createClassroomThread(goalId, { signal, cookie }),
    retry: shouldRetryQuery,
    staleTime: 60_000,
  });
}

/** REST snapshot for SSE calibration (periodic refetch). */
export function classroomThreadQueryOptions(
  threadId: string,
  { cookie }: CookieOpts = {}
) {
  return queryOptions({
    queryKey: queryKeys.classroomThread(threadId),
    queryFn: ({ signal }) => getClassroomThread(threadId, { signal, cookie }),
    retry: shouldRetryQuery,
    refetchInterval: 30_000,
  });
}

/** N-03 history hydrate — run once before enabling SSE. */
export function classroomHistoryQueryOptions(
  threadId: string,
  { cookie }: CookieOpts = {}
) {
  return queryOptions({
    queryKey: queryKeys.classroomHistory(threadId),
    queryFn: ({ signal }) => getClassroomHistory(threadId, { signal, cookie }),
    retry: shouldRetryQuery,
    // Stay quiet while the page is open (SSE owns live updates), but always
    // refetch when the classroom screen mounts again after leaving.
    staleTime: Number.POSITIVE_INFINITY,
    refetchOnMount: 'always',
  });
}

export function healthQueryOptions() {
  return queryOptions({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => checkHealth(signal),
    retry: shouldRetryQuery,
  });
}

export function meQueryOptions({ cookie }: CookieOpts = {}) {
  return queryOptions({
    queryKey: queryKeys.me,
    queryFn: ({ signal }) => getMe({ signal, cookie }),
    retry: shouldRetryQuery,
  });
}

export function profileQueryOptions({ cookie }: CookieOpts = {}) {
  return queryOptions({
    queryKey: queryKeys.profile,
    queryFn: ({ signal }) => getProfile({ signal, cookie }),
    retry: shouldRetryQuery,
  });
}

export function pointsQueryOptions({ cookie }: CookieOpts = {}) {
  return queryOptions({
    queryKey: queryKeys.points,
    queryFn: ({ signal }) => getPoints({ signal, cookie }),
    retry: shouldRetryQuery,
  });
}

export function badgesQueryOptions({ cookie }: CookieOpts = {}) {
  return queryOptions({
    queryKey: queryKeys.badges,
    queryFn: ({ signal }) => getBadges({ signal, cookie }),
    retry: shouldRetryQuery,
  });
}

export function goalsListQueryOptions({ cookie }: CookieOpts = {}) {
  return queryOptions({
    queryKey: queryKeys.goals,
    queryFn: ({ signal }) => listGoals({ signal, cookie }),
    retry: shouldRetryQuery,
  });
}

export function goalQueryOptions(goalId: string, { cookie }: CookieOpts = {}) {
  return queryOptions({
    queryKey: queryKeys.goal(goalId),
    queryFn: ({ signal }) => getGoal(goalId, { signal, cookie }),
    retry: shouldRetryQuery,
  });
}

/** Only enable while goal is diagnosing — never after plan_ready (422). */
export function diagnosticQueryOptions(
  goalId: string,
  { cookie }: CookieOpts = {}
) {
  return queryOptions({
    queryKey: queryKeys.diagnostic(goalId),
    queryFn: ({ signal }) => getDiagnostic(goalId, { signal, cookie }),
    retry: shouldRetryQuery,
  });
}

/** Enable for plan_ready / awaiting_confirmation (and after confirm for display). */
export function planQueryOptions(goalId: string, { cookie }: CookieOpts = {}) {
  return queryOptions({
    queryKey: queryKeys.plan(goalId),
    queryFn: ({ signal }) => getPlan(goalId, { signal, cookie }),
    retry: shouldRetryQuery,
  });
}

/** Enable only for confirmed (active) goals — else backend returns 422. */
export function projectQueryOptions(
  goalId: string,
  { cookie }: CookieOpts = {}
) {
  return queryOptions({
    queryKey: queryKeys.project(goalId),
    queryFn: ({ signal }) => getGoalProject(goalId, { signal, cookie }),
    retry: shouldRetryQuery,
  });
}

export function practicesListQueryOptions({ cookie }: CookieOpts = {}) {
  return queryOptions({
    queryKey: queryKeys.practices,
    queryFn: ({ signal }) => listMyPractices({ limit: 50 }, { signal, cookie }),
    retry: shouldRetryQuery,
  });
}

export function practiceQueryOptions(
  practiceId: string,
  { cookie }: CookieOpts = {}
) {
  return queryOptions({
    queryKey: queryKeys.practice(practiceId),
    queryFn: ({ signal }) => getPractice(practiceId, { signal, cookie }),
    retry: shouldRetryQuery,
  });
}

export function practiceSnapshotsQueryOptions(
  practiceId: string,
  { cookie }: CookieOpts = {}
) {
  return queryOptions({
    queryKey: queryKeys.practiceSnapshots(practiceId),
    queryFn: ({ signal }) =>
      listPracticeSnapshots(practiceId, { signal, cookie }),
    retry: shouldRetryQuery,
  });
}
