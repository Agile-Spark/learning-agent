import { Suspense } from 'react';
import { getTranslations } from 'next-intl/server';
import { RegisterForm } from '@/components/auth/register-form';
import { LocaleSwitcher } from '@/components/i18n/locale-switcher';
import { Link } from '@/i18n/navigation';

export default async function RegisterPage() {
  const t = await getTranslations('auth');
  const tBrand = await getTranslations();

  return (
    <div className="min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <Link href="/" className="text-xl font-semibold tracking-wide">
          {tBrand('brand')}
        </Link>
        <LocaleSwitcher />
      </header>
      <main className="mx-auto max-w-6xl px-6 pb-16">
        <h1 className="text-4xl">{t('registerTitle')}</h1>
        <Suspense fallback={<p className="mt-8 text-[var(--muted)]">…</p>}>
          <RegisterForm />
        </Suspense>
      </main>
    </div>
  );
}
