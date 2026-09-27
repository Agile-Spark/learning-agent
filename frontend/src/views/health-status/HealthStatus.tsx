'use client';

import { useTranslations } from 'next-intl';
import { healthQueryOptions } from '@/lib/query/options';
import { Button } from '@heroui/react';
import { useQuery } from '@tanstack/react-query';

export function HealthStatus() {
  const t = useTranslations('health');
  const query = useQuery(healthQueryOptions());

  return (
    <div className="text-sm text-muted" role="status">
      {query.isPending ? (
        t('loading')
      ) : query.isSuccess ? (
        t('ok')
      ) : (
        <Button size="sm" variant="ghost" onPress={() => void query.refetch()}>
          {t('retry')}
        </Button>
      )}
    </div>
  );
}
