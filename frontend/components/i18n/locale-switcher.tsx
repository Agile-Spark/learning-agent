'use client';

import { useLocale, useTranslations } from 'next-intl';
import { usePathname, useRouter } from '@/i18n/navigation';
import type { AppLocale } from '@/i18n/routing';

export function LocaleSwitcher({ className = '' }: { className?: string }) {
  const t = useTranslations('language');
  const locale = useLocale() as AppLocale;
  const router = useRouter();
  const pathname = usePathname();

  const switchTo = (next: AppLocale) => {
    if (next === locale) {
      return;
    }
    router.replace(pathname, { locale: next });
  };

  return (
    <div
      className={`inline-flex items-center gap-1 text-sm ${className}`}
      role="group"
      aria-label={t('label')}
    >
      <button
        type="button"
        className={
          locale === 'zh'
            ? 'font-medium text-[var(--foreground)]'
            : 'text-[var(--muted)] hover:text-[var(--foreground)]'
        }
        aria-pressed={locale === 'zh'}
        aria-label={t('switchToZh')}
        onClick={() => switchTo('zh')}
      >
        {t('zh')}
      </button>
      <span className="text-[var(--muted)]" aria-hidden>
        |
      </span>
      <button
        type="button"
        className={
          locale === 'en'
            ? 'font-medium text-[var(--foreground)]'
            : 'text-[var(--muted)] hover:text-[var(--foreground)]'
        }
        aria-pressed={locale === 'en'}
        aria-label={t('switchToEn')}
        onClick={() => switchTo('en')}
      >
        {t('en')}
      </button>
    </div>
  );
}
