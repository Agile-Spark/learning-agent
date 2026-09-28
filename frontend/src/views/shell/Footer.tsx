'use client';

import { useTranslations } from 'next-intl';
import { LocaleSwitcher } from '@/components/locale-switcher';
import { ThemeSwitch } from '@/components/theme-switch';

const COPYRIGHT_YEAR = new Date().getFullYear();

export function Footer() {
  const t = useTranslations();

  return (
    <footer className="mx-auto w-full max-w-7xl px-4 py-4 sm:px-6 sm:py-0">
      <div className="flex w-full flex-col gap-3 sm:min-h-16 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
        <p className="min-w-0 text-sm text-pretty text-muted">
          {t('footer.copyright', {
            year: COPYRIGHT_YEAR,
            brand: t('brand'),
          })}
        </p>
        <div className="flex shrink-0 items-center gap-1 self-end sm:self-auto">
          <ThemeSwitch />
          <LocaleSwitcher variant="icon" />
        </div>
      </div>
    </footer>
  );
}
