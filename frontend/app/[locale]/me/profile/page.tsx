'use client';

import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { ProfileSetupPanel } from '@/components/profile/profile-setup-panel';
import { Shell } from '@/components/shell';
import { usePathname } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import { useMeQuery } from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';

export default function ProfilePage() {
  return (
    <Shell>
      <ProfilePageContent />
    </Shell>
  );
}

function ProfilePageContent() {
  const t = useTranslations('me');
  const apiErrorMessage = useApiErrorMessage();
  const pathname = usePathname();
  const meQuery = useMeQuery();

  if (meQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(meQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => void meQuery.refetch()}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  if (!meQuery.isSuccess) {
    return (
      <section className="mx-auto max-w-7xl py-8">
        <h1 className="la-account-title">{t('signedOutTitle')}</h1>
        <p className="mt-3 max-w-lg text-[var(--muted)]">
          {t('signedOutBody')}
        </p>
        <AuthGateActions returnPath={pathname} className="mt-6" />
      </section>
    );
  }

  return <ProfileSetupPanel profile={null} />;
}
