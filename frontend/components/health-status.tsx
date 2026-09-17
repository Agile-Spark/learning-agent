'use client';

import { useTranslations } from 'next-intl';
import { healthQueryOptions } from '@/lib/query/options';
import { useQuery } from '@tanstack/react-query';

export function HealthStatus() {
  const t = useTranslations('health');
  const query = useQuery(healthQueryOptions());

  return (
    <div className="text-sm text-[var(--muted)]" role="status">
      {query.isPending ? (
        t('loading')
      ) : query.isSuccess ? (
        t('ok')
      ) : (
        <button
          className="underline"
          type="button"
          onClick={() => void query.refetch()}
        >
          {t('retry')}
        </button>
      )}
    </div>
  );
}
