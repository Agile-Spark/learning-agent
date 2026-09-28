'use client';

import { useTranslations } from 'next-intl';
import { Navbar } from '@/components/navbar';
import { Link, usePathname, useRouter } from '@/i18n/navigation';
import { useLogoutMutation, useMeQuery } from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import { isSetupComplete } from '@/lib/schemas/me';
import { Avatar, Button, Dropdown, Label, Typography } from '@heroui/react';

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

export function Header() {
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

  return (
    <Navbar
      hideOnScroll
      className="border-b border-border"
      navigate={(href) => {
        router.push(href);
      }}
      position="sticky"
      maxWidth="full"
    >
      <Navbar.Header className="mx-auto max-w-7xl! min-w-0">
        <Navbar.Brand className="min-w-0 shrink">
          <Link
            href={setupIncomplete ? '/setup' : '/'}
            className="flex min-w-0 items-center gap-2"
          >
            <img
              src="/logo.png"
              alt=""
              width={32}
              height={32}
              className="size-8 shrink-0"
            />
            <Typography type="h4" className="truncate">
              {t('brand')}
            </Typography>
          </Link>
        </Navbar.Brand>

        <div className="hidden md:flex md:items-center">
          <Navbar.Content>
            {NAV.map((item) => (
              <Navbar.Item
                key={item.href}
                href={item.href}
                isCurrent={isCurrent(pathname, item.href)}
              >
                {t(`nav.${item.key}`)}
              </Navbar.Item>
            ))}
          </Navbar.Content>
        </div>

        <Navbar.Spacer />

        <Navbar.Content className="shrink-0">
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
                      window.location.reload();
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
            <div className="hidden sm:block">
              <Navbar.Item href="/login">{tAuth('login')}</Navbar.Item>
            </div>
          )}
          <div className="md:hidden">
            <Navbar.MenuToggle srLabel={t('nav.openMenu')} />
          </div>
        </Navbar.Content>
      </Navbar.Header>

      <div className="md:hidden">
        <Navbar.Menu className="border-b border-border">
          {NAV.map((item) => (
            <Navbar.MenuItem
              key={item.href}
              href={item.href}
              isCurrent={isCurrent(pathname, item.href)}
            >
              {t(`nav.${item.key}`)}
            </Navbar.MenuItem>
          ))}
          {!sessionUnknown && !authenticated ? (
            <Navbar.MenuItem href="/login">{tAuth('login')}</Navbar.MenuItem>
          ) : null}
        </Navbar.Menu>
      </div>
    </Navbar>
  );
}
