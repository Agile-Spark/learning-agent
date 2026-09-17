'use client';

import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { Link, useRouter } from '@/i18n/navigation';
import { ApiError } from '@/lib/api/errors';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import { sanitizeNextPath } from '@/lib/auth/safe-next';
import { useMeQuery, useRegisterMutation } from '@/lib/query/hooks';
import { registerRequestSchema } from '@/lib/schemas/me';

export function RegisterForm() {
  const t = useTranslations('auth');
  const apiErrorMessage = useApiErrorMessage();
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = useMemo(
    () => sanitizeNextPath(searchParams.get('next')),
    [searchParams]
  );

  const meQuery = useMeQuery();
  const registerMutation = useRegisterMutation();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<{
    email?: string;
    password?: string;
    confirmPassword?: string;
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
        {t('registering')}
      </p>
    );
  }

  const onSubmit = (event: React.SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);

    const nextErrors: {
      email?: string;
      password?: string;
      confirmPassword?: string;
    } = {};

    if (password !== confirmPassword) {
      nextErrors.confirmPassword = t('passwordMismatch');
    }

    const body = {
      email,
      password,
      ...(displayName.trim() ? { display_name: displayName.trim() } : {}),
    };
    const parsed = registerRequestSchema.safeParse(body);
    if (!parsed.success) {
      for (const issue of parsed.error.issues) {
        const path = issue.path[0];
        if (path === 'email') {
          nextErrors.email =
            email.trim() === '' ? t('emailRequired') : t('emailInvalid');
        }
        if (path === 'password') {
          nextErrors.password =
            password.length === 0
              ? t('passwordRequired')
              : t('passwordTooShort');
        }
      }
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors);
      return;
    }
    if (!parsed.success) {
      return;
    }

    setFieldErrors({});
    registerMutation.mutate(parsed.data, {
      onSuccess: () => {
        router.replace(nextPath);
      },
      onError: (err) => {
        if (
          err instanceof ApiError &&
          err.code === 'EMAIL_ALREADY_REGISTERED'
        ) {
          setFieldErrors({ email: apiErrorMessage(err) });
          setFormError(null);
          return;
        }
        setFormError(apiErrorMessage(err));
      },
    });
  };

  const busy = registerMutation.isPending;

  if (meQuery.isPending && !meQuery.isError) {
    return (
      <p className="text-[var(--muted)]" role="status">
        {t('registering')}
      </p>
    );
  }

  return (
    <form className="mt-8 grid max-w-md gap-5" onSubmit={onSubmit} noValidate>
      <div>
        <label htmlFor="register-email" className="text-sm font-medium">
          {t('email')}
        </label>
        <input
          id="register-email"
          name="email"
          type="email"
          autoComplete="email"
          className="mt-2 w-full rounded-xl border border-black/15 bg-white px-4 py-3"
          placeholder={t('emailPlaceholder')}
          value={email}
          disabled={busy}
          aria-invalid={Boolean(fieldErrors.email)}
          aria-describedby={
            fieldErrors.email ? 'register-email-error' : undefined
          }
          onChange={(e) => setEmail(e.target.value)}
        />
        {fieldErrors.email ? (
          <p
            id="register-email-error"
            className="mt-2 text-sm text-red-800"
            role="alert"
          >
            {fieldErrors.email}
          </p>
        ) : null}
      </div>

      <div>
        <label htmlFor="register-display-name" className="text-sm font-medium">
          {t('displayName')}
        </label>
        <input
          id="register-display-name"
          name="display_name"
          type="text"
          autoComplete="nickname"
          className="mt-2 w-full rounded-xl border border-black/15 bg-white px-4 py-3"
          placeholder={t('displayNamePlaceholder')}
          value={displayName}
          disabled={busy}
          onChange={(e) => setDisplayName(e.target.value)}
        />
      </div>

      <div>
        <div className="flex items-center justify-between gap-3">
          <label htmlFor="register-password" className="text-sm font-medium">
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
          id="register-password"
          name="password"
          type={showPassword ? 'text' : 'password'}
          autoComplete="new-password"
          className="mt-2 w-full rounded-xl border border-black/15 bg-white px-4 py-3"
          placeholder={t('passwordPlaceholder')}
          value={password}
          disabled={busy}
          aria-invalid={Boolean(fieldErrors.password)}
          aria-describedby={
            fieldErrors.password ? 'register-password-error' : undefined
          }
          onChange={(e) => setPassword(e.target.value)}
        />
        {fieldErrors.password ? (
          <p
            id="register-password-error"
            className="mt-2 text-sm text-red-800"
            role="alert"
          >
            {fieldErrors.password}
          </p>
        ) : null}
      </div>

      <div>
        <label
          htmlFor="register-confirm-password"
          className="text-sm font-medium"
        >
          {t('confirmPassword')}
        </label>
        <input
          id="register-confirm-password"
          name="confirm_password"
          type={showPassword ? 'text' : 'password'}
          autoComplete="new-password"
          className="mt-2 w-full rounded-xl border border-black/15 bg-white px-4 py-3"
          value={confirmPassword}
          disabled={busy}
          aria-invalid={Boolean(fieldErrors.confirmPassword)}
          aria-describedby={
            fieldErrors.confirmPassword
              ? 'register-confirm-password-error'
              : undefined
          }
          onChange={(e) => setConfirmPassword(e.target.value)}
        />
        {fieldErrors.confirmPassword ? (
          <p
            id="register-confirm-password-error"
            className="mt-2 text-sm text-red-800"
            role="alert"
          >
            {fieldErrors.confirmPassword}
          </p>
        ) : null}
      </div>

      <p className="text-sm text-[var(--muted)]">{t('adultNotice')}</p>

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
        {busy ? t('registering') : t('submitRegister')}
      </button>

      <p className="text-sm text-[var(--muted)]">
        {t('hasAccount')}{' '}
        <Link
          href={
            nextPath === '/'
              ? '/login'
              : `/login?next=${encodeURIComponent(nextPath)}`
          }
          className="underline"
        >
          {t('goLogin')}
        </Link>
      </p>
    </form>
  );
}
