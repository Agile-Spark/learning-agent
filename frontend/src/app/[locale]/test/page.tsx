'use client';

import { useTranslations } from 'next-intl';

export default function TestPage() {
  const t = useTranslations('loadingBox');

  return (
    <div className="flex size-full items-center justify-center">
      <section
        role="status"
        aria-label={t('label')}
        className="relative isolate h-48 w-62 overflow-hidden bg-background"
      >
        <video
          autoPlay
          loop
          muted
          playsInline
          preload="auto"
          aria-hidden
          src="/loading/loading.mp4"
          className="pointer-events-none absolute inset-0 size-full object-cover opacity-45 dark:opacity-100 dark:mix-blend-screen"
        />
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_bottom,var(--background),transparent_10%,transparent_90%,var(--background)),linear-gradient(to_right,var(--background),transparent_10%,transparent_90%,var(--background))] dark:bg-[linear-gradient(to_bottom,var(--background),transparent_20%,transparent_80%,var(--background)),linear-gradient(to_right,var(--background),transparent_20%,transparent_80%,var(--background))]"
        />
      </section>
    </div>
  );
}
