'use client';

import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { Link, useRouter } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import { sanitizeNextPath } from '@/lib/auth/safe-next';
import { useLoginMutation, useMeQuery } from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import { loginRequestSchema } from '@/lib/schemas/me';

export function LoginForm() {
  const t = useTranslations('auth');
  const apiErrorMessage = useApiErrorMessage();
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = useMemo(
    () => sanitizeNextPath(searchParams.get('next')),
    [searchParams]
  );

  const meQuery = useMeQuery();
  const loginMutation = useLoginMutation();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<{
    email?: string;
    password?: string;
  }>({});
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (meQuery.isSuccess) {
      router.replace(nextPath);
    }
  }, [meQuery.isSuccess, nextPath, router]);

  if (meQuery.isSuccess) {
    return (
      <p className="text-[var(--muted)]" role="status">
        {t('loggingIn')}
      </p>
    );
  }

  const onSubmit = (event: React.SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    const parsed = loginRequestSchema.safeParse({ email, password });
    if (!parsed.success) {
      const nextErrors: { email?: string; password?: string } = {};
      for (const issue of parsed.error.issues) {
        const path = issue.path[0];
        if (path === 'email') {
          nextErrors.email =
            email.trim() === '' ? t('emailRequired') : t('emailInvalid');
        }
        if (path === 'password') {
          nextErrors.password = t('passwordRequired');
        }
      }
      setFieldErrors(nextErrors);
      return;
    }
    setFieldErrors({});
    loginMutation.mutate(parsed.data, {
      onSuccess: () => {
        router.replace(nextPath);
      },
      onError: (err) => {
        setPassword('');
        setFormError(apiErrorMessage(err));
      },
    });
  };

  const busy = loginMutation.isPending;
  const sessionLoading =
    meQuery.isPending || (meQuery.isError && !isUnauthenticated(meQuery.error));

  if (sessionLoading && !meQuery.isError) {
    return (
      <p className="text-[var(--muted)]" role="status">
        {t('loggingIn')}
      </p>
    );
  }

  return (
    <form className="mt-8 grid max-w-md gap-5" onSubmit={onSubmit} noValidate>
      <div>
        <label htmlFor="login-email" className="text-sm font-medium">
          {t('email')}
        </label>
        <input
          id="login-email"
          name="email"
          type="email"
          autoComplete="email"
          className="mt-2 w-full rounded-xl border border-black/15 bg-white px-4 py-3"
          placeholder={t('emailPlaceholder')}
          value={email}
          disabled={busy}
          aria-invalid={Boolean(fieldErrors.email)}
          aria-describedby={fieldErrors.email ? 'login-email-error' : undefined}
          onChange={(e) => setEmail(e.target.value)}
        />
        {fieldErrors.email ? (
          <p
            id="login-email-error"
            className="mt-2 text-sm text-red-800"
            role="alert"
          >
            {fieldErrors.email}
          </p>
        ) : null}
      </div>

      <div>
        <div className="flex items-center justify-between gap-3">
          <label htmlFor="login-password" className="text-sm font-medium">
            {t('password')}
          </label>
          <button
            type="button"
            className="text-sm text-[var(--muted)] underline"
            onClick={() => setShowPassword((v) => !v)}
          >
            {showPassword ? t('hidePassword') : t('showPassword')}
          </button>
        </div>
        <input
          id="login-password"
          name="password"
          type={showPassword ? 'text' : 'password'}
          autoComplete="current-password"
          className="mt-2 w-full rounded-xl border border-black/15 bg-white px-4 py-3"
          placeholder={t('passwordPlaceholder')}
          value={password}
          disabled={busy}
          aria-invalid={Boolean(fieldErrors.password)}
          aria-describedby={
            fieldErrors.password ? 'login-password-error' : undefined
          }
          onChange={(e) => setPassword(e.target.value)}
        />
        {fieldErrors.password ? (
          <p
            id="login-password-error"
            className="mt-2 text-sm text-red-800"
            role="alert"
          >
            {fieldErrors.password}
          </p>
        ) : null}
      </div>

      {formError ? (
        <p className="text-sm text-red-800" role="alert">
          {formError}
        </p>
      ) : null}

      <button
        type="submit"
        className="rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
        disabled={busy}
      >
        {busy ? t('loggingIn') : t('submitLogin')}
      </button>

      <p className="text-sm text-[var(--muted)]">
        {t('noAccount')}{' '}
        <Link
          href={
            nextPath === '/'
              ? '/register'
              : `/register?next=${encodeURIComponent(nextPath)}`
          }
          className="underline"
        >
          {t('goRegister')}
        </Link>
      </p>
    </form>
  );
}
