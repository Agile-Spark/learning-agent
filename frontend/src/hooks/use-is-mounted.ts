import { useSyncExternalStore } from 'react';

function subscribe() {
  return () => {};
}

export function useIsMounted() {
  const mounted = useSyncExternalStore(
    subscribe,
    () => true,
    () => false
  );

  return mounted;
}
