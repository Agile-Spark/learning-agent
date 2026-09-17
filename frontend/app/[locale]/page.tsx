import { cookies } from 'next/headers';
import { PersonalCenter } from '@/components/me/personal-center';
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

  void queryClient.query(healthQueryOptions()).catch(() => undefined);

  if (hasSession) {
    void queryClient
      .query(meQueryOptions({ cookie: cookieHeader }))
      .catch(() => undefined);
    void queryClient
      .query(profileQueryOptions({ cookie: cookieHeader }))
      .catch(() => undefined);
    void queryClient
      .query(pointsQueryOptions({ cookie: cookieHeader }))
      .catch(() => undefined);
  }

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <Shell>
        <PersonalCenter />
      </Shell>
    </HydrationBoundary>
  );
}
