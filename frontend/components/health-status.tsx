'use client';

import { copy } from '@/lib/i18n';
import { healthQueryOptions } from '@/lib/query/options';
import { useQuery } from '@tanstack/react-query';

export function HealthStatus() {
  const query = useQuery(healthQueryOptions());

  return (
    <div className="text-sm text-[var(--muted)]" role="status">
      {query.isPending ? (
        copy.health.loading
      ) : query.isSuccess ? (
        copy.health.ok
      ) : (
        <button
          className="underline"
          type="button"
          onClick={() => void query.refetch()}
        >
          {copy.health.retry}
        </button>
      )}
    </div>
  );
}
