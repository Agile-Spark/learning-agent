'use client';

import { useEffect } from 'react';
import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { useRouter } from '@/i18n/navigation';
import { sanitizeNextPath } from '@/lib/auth/safe-next';

export function RegisterRedirect() {
  const t = useTranslations('auth');
  const router = useRouter();
  const searchParams = useSearchParams();

  useEffect(() => {
    const next = sanitizeNextPath(searchParams.get('next'), '');
    const params = new URLSearchParams({ step: 'register' });
    if (next && next !== '/') {
      params.set('next', next);
    }
    router.replace(`/login?${params.toString()}`);
  }, [router, searchParams]);

  return (
    <p className="text-sm text-[var(--slate)]" role="status">
      {t('loading')}
    </p>
  );
}
