'use client';

import { useTranslations } from 'next-intl';
import { useTheme } from 'next-themes';
import { useIsMounted } from '@/hooks/use-is-mounted';
import { Moon, Sun } from '@gravity-ui/icons';
import { Button } from '@heroui/react';

export function ThemeSwitch() {
  const t = useTranslations('theme');
  const { resolvedTheme, setTheme } = useTheme();
  const mounted = useIsMounted();
  const dark = mounted && resolvedTheme === 'dark';

  return (
    <Button
      isIconOnly
      size="sm"
      variant="ghost"
      isDisabled={!mounted}
      aria-label={dark ? t('switchToLight') : t('switchToDark')}
      onPress={() => setTheme(dark ? 'light' : 'dark')}
    >
      {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
    </Button>
  );
}
