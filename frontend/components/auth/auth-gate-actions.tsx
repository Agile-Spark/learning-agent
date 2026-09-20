'use client';

import { useTranslations } from 'next-intl';
import { Link } from '@/i18n/navigation';
import { loginHref } from '@/lib/auth/auth-href';

type AuthGateActionsProps = {
  returnPath?: string | null;
  className?: string;
};

/** Signed-out gate: one solid login button. Registration stays on the login page. */
export function AuthGateActions({
  returnPath,
  className = '',
}: AuthGateActionsProps) {
  const t = useTranslations('gate');

  return (
    <div className={className}>
      <Link href={loginHref(returnPath)} className="la-btn">
        {t('loginCta')}
      </Link>
    </div>
  );
}
