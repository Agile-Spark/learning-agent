'use client';

import { useTranslations } from 'next-intl';
import { LocaleSwitcher } from '@/components/locale-switcher';
import { ThemeSwitch } from '@/components/theme-switch';
import { Link } from '@/i18n/navigation';
import { Card, Separator, Surface, Typography } from '@heroui/react';

export function AccountFrame({
  children,
  tone = 'login',
  layout = 'split',
}: {
  children: React.ReactNode;
  tone?: 'login' | 'register';
  layout?: 'split' | 'centered';
}) {
  const t = useTranslations();
  const tAuth = useTranslations('auth');
  const headline =
    tone === 'register' ? tAuth('registerTitle') : tAuth('loginTitle');

  if (layout === 'centered') {
    return (
      <div className="flex min-h-dvh flex-col bg-background">
        <header className="flex shrink-0 items-center justify-between gap-3 px-4 py-4 sm:px-8">
          <Link href="/" className="inline-flex items-center gap-2">
            <img src="/logo.png" alt="" width={32} height={32} />
            <span className="font-semibold">{t('brand')}</span>
          </Link>
          <div className="flex items-center gap-1">
            <ThemeSwitch />
            <LocaleSwitcher variant="icon" />
          </div>
        </header>
        <main className="flex flex-1 items-center justify-center px-4 py-8">
          <AccountCard headline={headline} subtitle={t('subtitle')}>
            {children}
          </AccountCard>
        </main>
      </div>
    );
  }

  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1.1fr)_minmax(22rem,34rem)]">
      <Surface className="hidden flex-col justify-between bg-foreground p-10 text-background lg:flex">
        <Link
          href="/"
          className="inline-flex items-center gap-3 text-background"
        >
          <img src="/logo.png" alt="" width={40} height={40} />
          <span className="text-lg font-semibold tracking-tight">
            {t('brand')}
          </span>
        </Link>
        <div className="max-w-md">
          <Typography type="h1" className="text-background">
            {headline}
          </Typography>
          <p className="mt-4 text-lg leading-relaxed text-background/80">
            {t('subtitle')}
          </p>
        </div>
        <p className="max-w-md text-sm leading-relaxed text-background/70">
          {tAuth('adultNotice')}
        </p>
      </Surface>
      <div className="flex min-h-dvh flex-col bg-background">
        <header className="flex items-center justify-between gap-3 px-4 py-4 sm:px-8">
          <Link
            href="/"
            className="inline-flex items-center gap-2 lg:invisible"
          >
            <img src="/logo.png" alt="" width={32} height={32} />
            <span className="font-semibold">{t('brand')}</span>
          </Link>
          <LocaleSwitcher variant="icon" />
        </header>
        <main className="flex flex-1 items-center px-4 pb-12 sm:px-8">
          <AccountCard headline={headline} subtitle={t('subtitle')}>
            {children}
          </AccountCard>
        </main>
      </div>
    </div>
  );
}

function AccountCard({
  children,
  headline,
  subtitle,
}: {
  children: React.ReactNode;
  headline: string;
  subtitle: string;
}) {
  return (
    <Card className="w-full max-w-md">
      <Card.Header>
        <Card.Title>{headline}</Card.Title>
        <Card.Description>{subtitle}</Card.Description>
      </Card.Header>
      <Separator />
      <Card.Content className="pt-6">{children}</Card.Content>
    </Card>
  );
}
