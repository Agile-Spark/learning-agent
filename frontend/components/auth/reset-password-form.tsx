'use client';

import { useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { PasswordField } from '@/components/auth/password-field';
import { PasswordRules } from '@/components/auth/password-rules';
import { Link } from '@/i18n/navigation';
import { getPasswordResetPreview } from '@/lib/api/auth';
import { ApiError } from '@/lib/api/errors';
import { passwordIsValid } from '@/lib/auth/password-policy';
import { usePasswordResetMutation } from '@/lib/query/hooks';
import { passwordResetSubmitSchema } from '@/lib/schemas/me';
import { useQuery } from '@tanstack/react-query';

export function ResetPasswordForm() {
  const t = useTranslations('auth');
  const searchParams = useSearchParams();
  const token = searchParams.get('token') ?? searchParams.get('secret') ?? '';
  const resetMutation = usePasswordResetMutation();
  const preview = useQuery({
    queryKey: ['password-reset-preview', token],
    queryFn: () => getPasswordResetPreview(token),
    enabled: token.length > 0,
    retry: false,
  });

  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [invalid, setInvalid] = useState(false);

  if (done) {
    return (
      <section className="la-account la-card-lg">
        <h1 className="la-account-title">{t('resetDoneTitle')}</h1>
        <p className="mt-3 text-base text-[var(--ink)]">{t('resetDoneBody')}</p>
        <Link href="/login" className="la-btn mt-6">
          {t('login')}
        </Link>
      </section>
    );
  }

  if (!token || invalid || preview.data === 'invalid') {
    return <InvalidLink />;
  }

  if (preview.isPending) {
    return (
      <p className="la-account text-sm text-[var(--slate)]" role="status">
        {t('resetChecking')}
      </p>
    );
  }

  if (preview.isError || preview.data === 'unknown') {
    return (
      <section className="la-account la-card-lg" role="alert">
        <h1 className="la-account-title">{t('resetTitle')}</h1>
        <p className="mt-3 text-base">{t('resetCheckFailed')}</p>
        <button
          type="button"
          className="la-btn-secondary mt-6"
          onClick={() => void preview.refetch()}
        >
          {t('loading')}
        </button>
      </section>
    );
  }

  const canSubmit = passwordIsValid(password) && password === confirm;

  const onSubmit = (event: React.SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setConfirmError(password === confirm ? null : t('passwordMismatch'));
    const parsed = passwordResetSubmitSchema.safeParse({
      token,
      password,
      password_confirmation: confirm,
    });
    if (!parsed.success) {
      return;
    }
    setFormError(null);
    resetMutation.mutate(parsed.data, {
      onSuccess: () => setDone(true),
      onError: (err) => {
        if (!(err instanceof ApiError)) {
          setFormError(t('requestFailed'));
          return;
        }
        if (
          err.code === 'PASSWORD_REUSED' ||
          (err.code === 'VALIDATION_ERROR' &&
            err.details?.field === 'password' &&
            err.message.toLowerCase().includes('different'))
        ) {
          setFormError(t('resetSame'));
          return;
        }
        if (
          err.code === 'VALIDATION_ERROR' &&
          err.details?.field === 'password_confirm'
        ) {
          setConfirmError(t('passwordMismatch'));
          return;
        }
        if (
          err.code === 'VALIDATION_ERROR' &&
          err.details?.field === 'password'
        ) {
          setFormError(t('requestFailed'));
          return;
        }
        if (err.status === 400 || err.status === 404) {
          setInvalid(true);
          return;
        }
        setFormError(t('requestFailed'));
      },
    });
  };

  return (
    <form className="la-account grid gap-4" onSubmit={onSubmit} noValidate>
      <h1 className="la-account-title">{t('resetTitle')}</h1>
      {formError ? (
        <p className="la-error" role="alert">
          {formError}
        </p>
      ) : null}
      <PasswordField
        id="reset-password"
        label={t('password')}
        value={password}
        autoComplete="new-password"
        disabled={resetMutation.isPending}
        onChange={setPassword}
      />
      <PasswordField
        id="reset-confirm"
        label={t('passwordAgain')}
        value={confirm}
        autoComplete="new-password"
        disabled={resetMutation.isPending}
        invalid={Boolean(confirmError)}
        error={confirmError}
        onChange={setConfirm}
      />
      <PasswordRules password={password} includeSame />
      <button
        type="submit"
        className="la-btn"
        disabled={!canSubmit || resetMutation.isPending}
      >
        {resetMutation.isPending ? t('resetSaving') : t('resetSave')}
      </button>
    </form>
  );
}

function InvalidLink() {
  const t = useTranslations('auth');
  return (
    <section className="la-account la-card-lg">
      <h1 className="la-account-title">{t('resetInvalidTitle')}</h1>
      <p className="mt-3 text-base text-[var(--ink)]">
        {t('resetInvalidBody')}
      </p>
      <Link href="/login" className="la-btn mt-6">
        {t('login')}
      </Link>
    </section>
  );
}
