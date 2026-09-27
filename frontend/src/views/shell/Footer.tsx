'use client';

import { useTranslations } from 'next-intl';
import { LocaleSwitcher } from '@/components/locale-switcher';
import { ThemeSwitch } from '@/components/theme-switch';

const COPYRIGHT_YEAR = new Date().getFullYear();

export function Footer() {
  const t = useTranslations();

  return (
    <footer className="mx-auto w-full max-w-7xl px-4 sm:px-6">
      <div className="flex min-h-16 w-full flex-wrap items-center justify-between gap-3">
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
  );
}
