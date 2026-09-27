'use client';

import { useTranslations } from 'next-intl';
import { StreamMarkdown } from '@/components/markdown';
import { TextShimmer } from '@/components/text-shimmer';
import { Button } from '@heroui/react';

export function LiveText({ text, active }: { text: string; active: boolean }) {
  const t = useTranslations('stream');
  return (
    <div aria-busy={active || undefined}>
      {active ? <TextShimmer>{t('generating')}</TextShimmer> : null}
      <StreamMarkdown caret="block" isStreaming={active}>
        {text}
      </StreamMarkdown>
    </div>
  );
}

export function StreamFailure({ onRetry }: { onRetry: () => void }) {
  const t = useTranslations('stream');
  return (
    <div role="alert" className="grid gap-3">
      <p>{t('failed')}</p>
      <Button variant="secondary" onPress={onRetry}>
        {t('retry')}
      </Button>
    </div>
  );
}
