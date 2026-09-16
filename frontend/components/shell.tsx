import Link from 'next/link';
import { copy } from '@/lib/i18n';
export function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <Link href="/" className="text-xl font-semibold tracking-wide">
          {copy.brand}
        </Link>
        <nav className="flex gap-6 text-sm text-[var(--muted)]">
          <Link href="/">{copy.nav.home}</Link>
          <Link href="/goals">{copy.nav.goals}</Link>
          <Link href="/practices">{copy.nav.practices}</Link>
        </nav>
      </header>
      <main className="mx-auto max-w-6xl px-6 pb-16">{children}</main>
    </div>
  );
}
