'use client';

import { useTranslations } from 'next-intl';
import { LocaleSwitcher } from '@/components/i18n/locale-switcher';
import { Link } from '@/i18n/navigation';
import { useLogoutMutation, useMeQuery } from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';

export function Shell({ children }: { children: React.ReactNode }) {
  const t = useTranslations();
  const tAuth = useTranslations('auth');
  const meQuery = useMeQuery();
  const logoutMutation = useLogoutMutation();

  const authenticated = meQuery.isSuccess;
  const sessionUnknown =
    meQuery.isPending || (meQuery.isError && !isUnauthenticated(meQuery.error));

  return (
    <div className="min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-6">
        <Link href="/" className="text-xl font-semibold tracking-wide">
          {t('brand')}
        </Link>
        <nav className="flex flex-wrap items-center justify-end gap-4 text-sm text-[var(--muted)] sm:gap-6">
          <Link href="/">{t('nav.home')}</Link>
          <Link href="/goals">{t('nav.goals')}</Link>
          <Link href="/practices">{t('nav.practices')}</Link>
          <LocaleSwitcher />
          {sessionUnknown ? null : authenticated ? (
            <div className="flex items-center gap-3">
              <span className="max-w-[10rem] truncate text-[var(--foreground)]">
                {meQuery.data?.display_name?.trim() ||
                  meQuery.data?.email ||
                  tAuth('accountMenu')}
              </span>
              <button
                type="button"
                className="underline disabled:opacity-50"
                disabled={logoutMutation.isPending}
                onClick={() => logoutMutation.mutate()}
              >
                {logoutMutation.isPending
                  ? tAuth('loggingOut')
                  : tAuth('logout')}
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-3">
              <Link href="/login" className="underline">
                {tAuth('login')}
              </Link>
              <Link href="/register" className="underline">
                {tAuth('register')}
              </Link>
            </div>
          )}
        </nav>
      </header>
      <main className="mx-auto max-w-6xl px-6 pb-16">{children}</main>
    </div>
  );
}
