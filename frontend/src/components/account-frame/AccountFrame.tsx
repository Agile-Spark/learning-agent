'use client';

import type { CSSProperties } from 'react';
import { useTranslations } from 'next-intl';
import { LocaleSwitcher } from '@/components/locale-switcher';
import { ThemeSwitch } from '@/components/theme-switch';
import { Link } from '@/i18n/navigation';

export function AccountFrame({ children }: { children: React.ReactNode }) {
  const t = useTranslations();
  const tAuth = useTranslations('auth');

  return (
    <div
      className="relative flex min-h-dvh items-center justify-center bg-[#e7edf3] px-4 py-8"
      data-theme="light"
      style={loginAccent}
    >
      <header className="absolute inset-x-0 top-0 flex items-center justify-end gap-1 px-4 py-4 sm:px-6">
        <ThemeSwitch />
        <LocaleSwitcher variant="icon" />
      </header>
      <div className="grid w-full max-w-6xl overflow-hidden rounded-[28px] bg-white shadow-[0_30px_80px_rgba(15,23,42,0.08)] lg:min-h-170 lg:grid-cols-2">
        <section className="flex flex-col px-6 py-10 sm:px-12">
          <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center pt-10">
            <Link href="/" className="mx-auto inline-flex items-center gap-2">
              <img src="/logo.png" alt="" width={32} height={32} />
              <span className="text-2xl font-semibold tracking-tight">
                {t('brand')}
              </span>
            </Link>
            <p className="mt-2 text-center text-sm text-muted">
              {t('subtitle')}
            </p>
            <div className="mt-8">{children}</div>
          </div>
          <p className="mx-auto mt-10 max-w-md text-center text-xs leading-relaxed text-pretty text-muted">
            {tAuth('adultNotice')}
          </p>
        </section>
        <LoginArtwork />
      </div>
    </div>
  );
}

const loginAccent = {
  '--accent': '#2f6bff',
  '--accent-hover': '#2457db',
  '--accent-foreground': '#ffffff',
} as CSSProperties;

function LoginArtwork() {
  return (
    <aside className="relative hidden overflow-hidden bg-[linear-gradient(180deg,#e8f4ff_0%,#b9dcff_55%,#8ec8fb_100%)] lg:block">
      <div
        className="pointer-events-none absolute inset-0 opacity-60"
        style={{
          backgroundImage:
            'repeating-linear-gradient(90deg, transparent, transparent 46px, rgba(255,255,255,0.45) 46px, rgba(255,255,255,0.45) 47px)',
        }}
      />
      <svg
        aria-hidden
        className="absolute inset-0 m-auto size-90"
        viewBox="0 0 360 360"
      >
        <defs>
          <linearGradient id="vault-body" x1="0" x2="1" y1="0" y2="1">
            <stop offset="0%" stopColor="#7ec8ff" />
            <stop offset="55%" stopColor="#3d8dff" />
            <stop offset="100%" stopColor="#1d5ed8" />
          </linearGradient>
        </defs>
        <rect
          x="78"
          y="64"
          width="204"
          height="232"
          rx="36"
          fill="url(#vault-body)"
        />
        <rect
          x="98"
          y="88"
          width="164"
          height="184"
          rx="28"
          fill="#5aa8f5"
          opacity="0.35"
        />
        <circle cx="180" cy="168" r="48" fill="#d7f1ff" />
        <circle cx="180" cy="168" r="34" fill="#2f7fe8" />
        <circle cx="180" cy="168" r="10" fill="#e8f7ff" />
        <rect x="176" y="108" width="8" height="36" rx="4" fill="#e8f7ff" />
        <rect x="214" y="164" width="28" height="8" rx="4" fill="#e8f7ff" />
      </svg>
    </aside>
  );
}
