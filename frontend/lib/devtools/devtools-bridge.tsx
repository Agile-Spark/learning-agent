'use client';

import { useEffect } from 'react';
import { learningAgentDevtools } from '@/lib/devtools/event-client';
import { useMeQuery, useProfileQuery } from '@/lib/query/hooks';

/** Pushes live me/profile query state onto the typed Devtools event bus. */
export function LearningAgentDevtoolsBridge() {
  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const profileQuery = useProfileQuery(authenticated);

  useEffect(() => {
    learningAgentDevtools.emit('session-state', {
      authenticated,
      userId: meQuery.data?.user_id ?? null,
      displayName: meQuery.data?.display_name ?? null,
    });
  }, [authenticated, meQuery.data?.user_id, meQuery.data?.display_name]);

  useEffect(() => {
    learningAgentDevtools.emit('profile-state', {
      role: profileQuery.data?.role ?? null,
      profileVersion: profileQuery.data?.profile_version ?? null,
    });
  }, [profileQuery.data?.role, profileQuery.data?.profile_version]);

  return null;
}
