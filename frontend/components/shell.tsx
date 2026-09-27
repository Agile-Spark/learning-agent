'use client';

import { Fragment, useEffect } from 'react';
import { useTranslations } from 'next-intl';
import { LocaleSwitcher } from '@/components/i18n/locale-switcher';
import { Link, usePathname, useRouter } from '@/i18n/navigation';
import { useLogoutMutation, useMeQuery } from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import { isSetupComplete } from '@/lib/schemas/me';

const NAV = [
  { href: '/goals', key: 'goals' },
  { href: '/practices', key: 'practices' },
] as const;

function isCurrent(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

function avatarLetter(name: string): string {
  const trimmed = name.trim();
  return trimmed ? trimmed.slice(0, 1).toUpperCase() : '?';
}

export function Shell({ children }: { children: React.ReactNode }) {
  const t = useTranslations();
  const tAuth = useTranslations('auth');
  const pathname = usePathname();
  const router = useRouter();
  const meQuery = useMeQuery();
  const logoutMutation = useLogoutMutation();

  const authenticated = meQuery.isSuccess;
  const sessionUnknown =
    meQuery.isPending || (meQuery.isError && !isUnauthenticated(meQuery.error));
  const setupIncomplete =
    authenticated && meQuery.data ? !isSetupComplete(meQuery.data) : false;
  const accountOnly =
    setupIncomplete || pathname === '/setup' || pathname === '/reset-password';
  const immersivePage = pathname === '/' || pathname === '/me/profile';

  useEffect(() => {
    if (setupIncomplete && pathname !== '/setup') {
      router.replace('/setup');
    }
  }, [pathname, router, setupIncomplete]);

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-white">
      <header className="mx-auto flex w-full max-w-8xl shrink-0 flex-wrap items-center justify-between gap-3 border-b border-gray-200 px-4 py-4 sm:px-6">
        <Link href={setupIncomplete ? '/setup' : '/'} className="la-brand">
          <img src="/logo.png" alt="" width={32} height={32} />
          <span>{t('brand')}</span>
        </Link>
        <nav className="flex flex-wrap items-center justify-end gap-2">
          {authenticated && !accountOnly
            ? NAV.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className="la-btn-nav"
                  aria-current={
                    isCurrent(pathname, item.href) ? 'page' : undefined
                  }
                >
                  {t(`nav.${item.key}`)}
                </Link>
              ))
            : null}
          <LocaleSwitcher variant="icon" />
          {sessionUnknown ? null : authenticated ? (
            <div className="group relative">
              <button
                type="button"
                className="la-avatar"
                aria-haspopup="menu"
                aria-label={tAuth('accountMenu')}
              >
                {avatarLetter(
                  meQuery.data?.display_name?.trim() ||
                    meQuery.data?.email ||
                    ''
                )}
              </button>
              <div className="invisible absolute top-full right-0 z-20 pt-2 group-focus-within:visible group-hover:visible">
                <div className="la-menu" role="menu">
                  {setupIncomplete ? null : (
                    <Link href="/me" role="menuitem">
                      {t('nav.home')}
                    </Link>
                  )}
                  <button
                    type="button"
                    role="menuitem"
                    disabled={logoutMutation.isPending}
                    onClick={() => logoutMutation.mutate()}
                  >
                    {logoutMutation.isPending
                      ? tAuth('loggingOut')
                      : tAuth('logout')}
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <Link href="/login" className="la-btn">
              {tAuth('login')}
            </Link>
          )}
        </nav>
      </header>
      <main
        className={
          immersivePage
            ? 'mx-auto flex min-h-0 w-full max-w-7xl flex-1 flex-col overflow-hidden px-4 pb-0 sm:px-6'
            : 'mx-auto min-h-0 w-full max-w-7xl flex-1 overflow-y-auto px-4 pb-16 sm:px-6'
        }
      >
        {/* Pages are passed in as children and take no props, so a Shell
            update does not re-render them. After logout the header can show
            登录 while a page still paints the previous goal list. Remount when
            the session is no longer authenticated. Key must stay stable while
            /me is refetching, or pending ↔ signed-out flips forever. */}
        <Fragment key={authenticated ? 'session' : 'signed-out'}>
          {setupIncomplete && pathname !== '/setup' ? (
            <p className="text-sm text-[var(--slate)]" role="status">
              {tAuth('loading')}
            </p>
          ) : (
            children
          )}
        </Fragment>
      </main>
    </div>
  );
}
