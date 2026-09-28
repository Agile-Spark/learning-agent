'use client';

import type { CSSProperties } from 'react';
import { useTranslations } from 'next-intl';
import { LocaleSwitcher } from '@/components/locale-switcher';
import { ThemeSwitch } from '@/components/theme-switch';
import { Link } from '@/i18n/navigation';
import { AccountArtworkCarousel } from './AccountArtworkCarousel';

export function AccountFrame({ children }: { children: React.ReactNode }) {
  const t = useTranslations();
  const tAuth = useTranslations('auth');

  return (
    <div
      className="relative flex min-h-dvh items-start justify-center bg-[#eff3f7] px-4 py-8 text-foreground lg:items-center dark:bg-[#111c2c]"
      data-account-frame
      style={loginAccent}
    >
      <header className="absolute inset-x-0 top-0 flex items-center justify-end gap-1 px-4 py-4 sm:px-6">
        <ThemeSwitch />
        <LocaleSwitcher variant="icon" />
      </header>
      <div className="grid w-full max-w-6xl overflow-hidden rounded-[28px] bg-surface text-surface-foreground shadow-[0_30px_80px_rgba(15,23,42,0.08)] lg:min-h-180 lg:grid-cols-2 dark:shadow-[0_30px_80px_rgba(0,0,0,0.28)]">
        <section className="flex flex-col px-6 py-10 sm:px-12 dark:bg-[#192a40]">
          <div className="mx-auto flex w-full max-w-sm flex-1 flex-col pt-10 lg:pt-20">
            <Link href="/" className="mx-auto inline-flex items-center gap-2">
              <img src="/logo.png" alt="" width={32} height={32} />
              <span className="text-2xl font-semibold tracking-tight">
                {t('brand')}
              </span>
            </Link>
            <p className="mt-2 text-center text-sm text-muted">
              {t('subtitle')}
            </p>
            <div className="mt-8 min-h-96">{children}</div>
          </div>
          <p className="mx-auto mt-10 max-w-md text-center text-xs leading-relaxed text-pretty text-muted">
            {tAuth('adultNotice')}
          </p>
        </section>
        <AccountArtworkCarousel />
      </div>
    </div>
  );
}

const loginAccent = {
  '--accent': '#2f6bff',
  '--accent-hover': '#2457db',
  '--accent-foreground': '#ffffff',
} as CSSProperties;
