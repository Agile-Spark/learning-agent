'use client';

import { useTranslations } from 'next-intl';
import { LinkButton } from '@/components/link-button';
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
      <LinkButton href={loginHref(returnPath)}>{t('loginCta')}</LinkButton>
    </div>
  );
}
