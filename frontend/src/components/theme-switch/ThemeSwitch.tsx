'use client';

import { useSyncExternalStore } from 'react';
import { useTranslations } from 'next-intl';
import { useTheme } from 'next-themes';
import { Moon, Sun } from '@gravity-ui/icons';
import { Button } from '@heroui/react';

function subscribe() {
  return () => {};
}

export function ThemeSwitch() {
  const t = useTranslations('theme');
  const { resolvedTheme, setTheme } = useTheme();
  const mounted = useSyncExternalStore(
    subscribe,
    () => true,
    () => false
  );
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
