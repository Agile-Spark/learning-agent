'use client';

import { Fragment, useEffect } from 'react';
import { useTranslations } from 'next-intl';
import { LinkButton } from '@/components/link-button';
import { LocaleSwitcher } from '@/components/locale-switcher';
import { ThemeSwitch } from '@/components/theme-switch';
import { usePathname, useRouter } from '@/i18n/navigation';
import { useLogoutMutation, useMeQuery } from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import { isSetupComplete } from '@/lib/schemas/me';
import { Avatar, Button, Dropdown, Label } from '@heroui/react';

const COPYRIGHT_YEAR = new Date().getFullYear();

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
    <div className="flex h-dvh flex-col overflow-hidden bg-background">
      <header className="mx-auto min-h-16 w-full shrink-0 border-b border-border">
        <div className="mx-auto flex h-full max-w-8xl items-center justify-between">
          <LinkButton
            href={setupIncomplete ? '/setup' : '/'}
            variant="ghost"
            className="px-2"
          >
            <img src="/logo.png" alt="" width={32} height={32} />
            <span>{t('brand')}</span>
          </LinkButton>
          <nav className="flex flex-wrap items-center justify-end gap-2">
            {authenticated && !accountOnly
              ? NAV.map((item) => (
                  <LinkButton
                    key={item.href}
                    href={item.href}
                    size="sm"
                    variant={
                      isCurrent(pathname, item.href) ? 'secondary' : 'ghost'
                    }
                    aria-current={
                      isCurrent(pathname, item.href) ? 'page' : undefined
                    }
                  >
                    {t(`nav.${item.key}`)}
                  </LinkButton>
                ))
              : null}
            {sessionUnknown ? null : authenticated ? (
              <Dropdown>
                <Button
                  isIconOnly
                  variant="ghost"
                  aria-label={tAuth('accountMenu')}
                >
                  <Avatar size="sm">
                    <Avatar.Fallback>
                      {avatarLetter(
                        meQuery.data?.display_name?.trim() ||
                          meQuery.data?.email ||
                          ''
                      )}
                    </Avatar.Fallback>
                  </Avatar>
                </Button>
                <Dropdown.Popover>
                  <Dropdown.Menu
                    onAction={(key) => {
                      if (key === 'home') {
                        router.push('/me');
                        return;
                      }
                      if (key === 'logout') {
                        logoutMutation.mutate();
                      }
                    }}
                  >
                    {setupIncomplete ? (
                      <Dropdown.Item
                        id="logout"
                        textValue={tAuth('logout')}
                        variant="danger"
                        isDisabled={logoutMutation.isPending}
                      >
                        <Label>
                          {logoutMutation.isPending
                            ? tAuth('loggingOut')
                            : tAuth('logout')}
                        </Label>
                      </Dropdown.Item>
                    ) : (
                      <>
                        <Dropdown.Item id="home" textValue={t('nav.home')}>
                          <Label>{t('nav.home')}</Label>
                        </Dropdown.Item>
                        <Dropdown.Item
                          id="logout"
                          textValue={tAuth('logout')}
                          variant="danger"
                          isDisabled={logoutMutation.isPending}
                        >
                          <Label>
                            {logoutMutation.isPending
                              ? tAuth('loggingOut')
                              : tAuth('logout')}
                          </Label>
                        </Dropdown.Item>
                      </>
                    )}
                  </Dropdown.Menu>
                </Dropdown.Popover>
              </Dropdown>
            ) : (
              <LinkButton href="/login" size="sm">
                {tAuth('login')}
              </LinkButton>
            )}
          </nav>
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <main
          className={
            immersivePage
              ? 'mx-auto flex h-full w-full max-w-7xl flex-col overflow-hidden px-4 sm:px-6'
              : 'mx-auto w-full max-w-7xl px-4 pb-8 sm:px-6'
          }
        >
          {/* Pages are passed in as children and take no props, so a Shell
            update does not re-render them. After logout the header can show
            登录 while a page still paints the previous goal list. Remount when
            the session is no longer authenticated. Key must stay stable while
            /me is refetching, or pending ↔ signed-out flips forever. */}
          <Fragment key={authenticated ? 'session' : 'signed-out'}>
            {setupIncomplete && pathname !== '/setup' ? (
              <p className="text-sm text-muted" role="status">
                {tAuth('loading')}
              </p>
            ) : (
              children
            )}
          </Fragment>
        </main>
        <footer className="w-full border-t border-border bg-background">
          <div className="mx-auto flex min-h-16 w-full max-w-8xl flex-wrap items-center justify-between gap-3 px-4 sm:px-6">
            <p className="text-sm text-muted">
              {t('footer.copyright', {
                year: COPYRIGHT_YEAR,
                brand: t('brand'),
              })}
            </p>
            <div className="flex flex-wrap items-center gap-1">
              <ThemeSwitch />
              <LocaleSwitcher variant="icon" />
            </div>
          </div>
        </footer>
      </div>
    </div>
  );
}
