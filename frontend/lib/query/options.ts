import { getMe, getPoints, getProfile } from '@/lib/api/me';
import { checkHealth } from '@/lib/health';
import { queryKeys } from '@/lib/query/keys';
import { shouldRetryQuery } from '@/lib/query/retry';
import { queryOptions } from '@tanstack/react-query';

type CookieOpts = { cookie?: string };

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
