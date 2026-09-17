'use client';

import { useTranslations } from 'next-intl';
import { Link } from '@/i18n/navigation';
import { loginHref, registerHref } from '@/lib/auth/auth-href';

type AuthGateActionsProps = {
  /** Current path for post-login return (`next`). */
  returnPath?: string | null;
  showHomeLink?: boolean;
  className?: string;
};

/**
 * Formal login / register CTAs for signed-out gates (replaces dev login).
 */
export function AuthGateActions({
  returnPath,
  showHomeLink = false,
  className = '',
}: AuthGateActionsProps) {
  const t = useTranslations('gate');
  const tAuth = useTranslations('auth');

  return (
    <div className={`flex flex-wrap gap-3 ${className}`}>
      <Link
        href={loginHref(returnPath)}
        className="rounded-full bg-[var(--accent)] px-5 py-3 text-white"
      >
        {t('loginCta')}
      </Link>
      <Link
        href={registerHref(returnPath)}
        className="rounded-full border border-black/15 px-5 py-3"
      >
        {t('registerCta')}
      </Link>
      {showHomeLink ? (
        <Link
          href="/"
          className="rounded-full border border-black/15 px-5 py-3"
        >
          {t('goHome')}
        </Link>
      ) : null}
      <span className="sr-only">{tAuth('login')}</span>
    </div>
  );
}
