'use client';

import { useLocale, useTranslations } from 'next-intl';
import { usePathname, useRouter } from '@/i18n/navigation';
import type { AppLocale } from '@/i18n/routing';
import { Globe } from '@gravity-ui/icons';
import { Button, ToggleButton } from '@heroui/react';

export function LocaleSwitcher({
  className = '',
  variant = 'text',
}: {
  className?: string;
  variant?: 'text' | 'icon';
}) {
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

  if (variant === 'icon') {
    const next: AppLocale = locale === 'zh' ? 'en' : 'zh';
    const label = next === 'zh' ? t('switchToZh') : t('switchToEn');
    return (
      <Button
        isIconOnly
        size="sm"
        variant="ghost"
        className={className}
        aria-label={label}
        onPress={() => switchTo(next)}
      >
        <Globe className="size-4" />
      </Button>
    );
  }

  return (
    <div
      className={`inline-flex items-center gap-1 ${className}`}
      role="group"
      aria-label={t('label')}
    >
      <ToggleButton
        size="sm"
        isSelected={locale === 'zh'}
        aria-label={t('switchToZh')}
        onChange={() => switchTo('zh')}
      >
        {t('zh')}
      </ToggleButton>
      <ToggleButton
        size="sm"
        isSelected={locale === 'en'}
        aria-label={t('switchToEn')}
        onChange={() => switchTo('en')}
      >
        {t('en')}
      </ToggleButton>
    </div>
  );
}
