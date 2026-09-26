import { cookies } from 'next/headers';
import { GoalsDashboard } from '@/components/goals/goals-dashborad';
import { Shell } from '@/components/shell';
import { getQueryClient } from '@/lib/query/get-query-client';
import {
  healthQueryOptions,
  meQueryOptions,
  pointsQueryOptions,
  profileQueryOptions,
} from '@/lib/query/options';
import { dehydrate, HydrationBoundary } from '@tanstack/react-query';

const SESSION_COOKIE = 'la_session';

export default async function Home() {
  const queryClient = getQueryClient();
  const cookieStore = await cookies();
  const cookieHeader = cookieStore.toString();
  const hasSession = cookieStore.has(SESSION_COOKIE);

  // Await so dehydrated state is success/error, not pending. Pending queries
  // stream to the client as resolved data while SSR still painted the loading
  // branch, which fails hydration.
  const prefetches: Array<Promise<unknown>> = [
    queryClient.query(healthQueryOptions()).catch(() => undefined),
  ];
  if (hasSession) {
    prefetches.push(
      queryClient
        .query(meQueryOptions({ cookie: cookieHeader }))
        .catch(() => undefined),
      queryClient
        .query(profileQueryOptions({ cookie: cookieHeader }))
        .catch(() => undefined),
      queryClient
        .query(pointsQueryOptions({ cookie: cookieHeader }))
        .catch(() => undefined)
    );
  }
  await Promise.all(prefetches);

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <Shell>
        <GoalsDashboard />
      </Shell>
    </HydrationBoundary>
  );
}
