'use client';

import { useTranslations } from 'next-intl';
import { LocaleSwitcher } from '@/components/i18n/locale-switcher';
import { Link } from '@/i18n/navigation';

export function AccountFrame({ children }: { children: React.ReactNode }) {
  const t = useTranslations();

  return (
    <div className="min-h-screen bg-white">
      <header className="mx-auto flex max-w-8xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
        <Link href="/" className="la-brand">
          <img src="/logo.png" alt="" width={32} height={32} />
          <span>{t('brand')}</span>
        </Link>
        <LocaleSwitcher variant="icon" />
      </header>
      <main className="mx-auto max-w-[1200px] px-4 pb-16 sm:px-6">
        {children}
      </main>
    </div>
  );
}
