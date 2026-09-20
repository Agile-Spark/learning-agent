'use client';

import { useMemo, useState } from 'react';
import { useTranslations } from 'next-intl';
import { PasswordField } from '@/components/auth/password-field';
import { PasswordRules } from '@/components/auth/password-rules';
import { useRouter } from '@/i18n/navigation';
import { ApiError } from '@/lib/api/errors';
import {
  passwordIsValid,
  TECH_DIRECTIONS,
  type TechDirection,
} from '@/lib/auth/password-policy';
import {
  useLogoutMutation,
  useMeQuery,
  useSetupMutation,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import { isSetupComplete, setupRequestSchema } from '@/lib/schemas/me';

export function SetupForm() {
  const t = useTranslations('auth');
  const tGate = useTranslations('gate');
  const router = useRouter();
  const meQuery = useMeQuery();
  const setupMutation = useSetupMutation();
  const logoutMutation = useLogoutMutation();

  const [nickname, setNickname] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [directions, setDirections] = useState<TechDirection[]>([]);
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null);
  const [avatarError, setAvatarError] = useState<string | null>(null);
  const [nicknameError, setNicknameError] = useState<string | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [directionError, setDirectionError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  const initial = nickname.trim().slice(0, 1) || '·';
  const canSubmit = useMemo(() => {
    return (
      nickname.trim().length > 0 &&
      passwordIsValid(password) &&
      password === confirm &&
      directions.length > 0
    );
  }, [nickname, password, confirm, directions]);

  if (meQuery.isPending) {
    return (
      <p className="la-setup text-sm text-[var(--slate)]" role="status">
        {t('loading')}
      </p>
    );
  }

  if (!meQuery.isSuccess || isUnauthenticated(meQuery.error)) {
    return (
      <section className="la-setup la-card-lg">
        <h1 className="la-account-title">{tGate('goalsTitle')}</h1>
        <p className="mt-3 text-base">{tGate('goalsBody')}</p>
        <button
          type="button"
          className="la-btn mt-6"
          onClick={() => router.push('/login')}
        >
          {t('login')}
        </button>
      </section>
    );
  }

  if (isSetupComplete(meQuery.data)) {
    router.replace('/');
    return (
      <p className="la-setup text-sm text-[var(--slate)]" role="status">
        {t('loading')}
      </p>
    );
  }

  const toggle = (value: TechDirection) => {
    setDirections((current) =>
      current.includes(value)
        ? current.filter((item) => item !== value)
        : [...current, value]
    );
    setDirectionError(null);
  };

  const onAvatar = async (file: File | undefined) => {
    setAvatarError(null);
    if (!file) {
      return;
    }
    try {
      const url = await readImage(file);
      setAvatarUrl(url);
    } catch {
      setAvatarUrl(null);
      setAvatarError(t('avatarUnreadable'));
    }
  };

  const onSubmit = (event: React.SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setNicknameError(nickname.trim() ? null : t('nicknameRequired'));
    setConfirmError(password === confirm ? null : t('passwordMismatch'));
    setDirectionError(directions.length > 0 ? null : t('directionRequired'));
    const parsed = setupRequestSchema.safeParse({
      display_name: nickname,
      password,
      password_confirmation: confirm,
      tech_directions: directions,
    });
    if (!parsed.success) {
      return;
    }
    setFormError(null);
    setupMutation.mutate(parsed.data, {
      onSuccess: () => {
        router.replace('/');
      },
      onError: (err) => {
        if (err instanceof ApiError && err.status === 409) {
          router.replace('/');
          return;
        }
        setFormError(t('requestFailed'));
      },
    });
  };

  const labels: Record<TechDirection, string> = {
    backend: t('directionBackend'),
    frontend: t('directionFrontend'),
    ai_application: t('directionAi'),
  };

  return (
    <form className="la-setup grid gap-5" onSubmit={onSubmit} noValidate>
      <div>
        <h1 className="la-account-title">{t('setupTitle')}</h1>
        <p className="mt-2 text-sm text-[var(--slate)]">{t('setupHint')}</p>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div
          className="flex h-16 w-16 items-center justify-center overflow-hidden rounded-full border border-[var(--bone)] bg-[var(--mist)] text-xl text-[var(--ink)]"
          aria-hidden="true"
        >
          {avatarUrl ? (
            // Local preview only. The setup API has no avatar upload.
            <img
              src={avatarUrl}
              alt=""
              className="h-full w-full object-cover"
            />
          ) : (
            initial
          )}
        </div>
        <div>
          <p className="la-label">{t('avatar')}</p>
          <p className="mt-1 text-sm text-[var(--slate)]">
            {t('avatarOptional')}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <label className="la-btn-secondary">
              {t('chooseAvatar')}
              <input
                type="file"
                accept="image/*"
                className="sr-only"
                onChange={(event) => {
                  void onAvatar(event.target.files?.[0]);
                }}
              />
            </label>
            {avatarUrl ? (
              <button
                type="button"
                className="la-link"
                onClick={() => {
                  setAvatarUrl(null);
                  setAvatarError(null);
                }}
              >
                {t('avatarDefault')}
              </button>
            ) : null}
          </div>
          {avatarError ? (
            <p className="la-error" role="alert">
              {avatarError}
            </p>
          ) : null}
        </div>
      </div>

      <div>
        <label htmlFor="setup-nickname" className="la-label">
          {t('nickname')}
        </label>
        <input
          id="setup-nickname"
          className="la-input"
          value={nickname}
          autoComplete="nickname"
          placeholder={t('nicknamePlaceholder')}
          disabled={setupMutation.isPending}
          aria-invalid={Boolean(nicknameError)}
          onChange={(event) => setNickname(event.target.value)}
        />
        {nicknameError ? (
          <p className="la-error" role="alert">
            {nicknameError}
          </p>
        ) : null}
      </div>

      <PasswordField
        id="setup-password"
        label={t('password')}
        value={password}
        autoComplete="new-password"
        disabled={setupMutation.isPending}
        onChange={setPassword}
      />
      <PasswordField
        id="setup-confirm"
        label={t('passwordAgain')}
        value={confirm}
        autoComplete="new-password"
        disabled={setupMutation.isPending}
        invalid={Boolean(confirmError)}
        error={confirmError}
        onChange={setConfirm}
      />
      <PasswordRules password={password} />

      <fieldset>
        <legend className="la-label">{t('directions')}</legend>
        <div className="mt-3 flex flex-wrap gap-2">
          {TECH_DIRECTIONS.map((value) => {
            const selected = directions.includes(value);
            return (
              <button
                key={value}
                type="button"
                className="la-tag"
                aria-pressed={selected}
                onClick={() => toggle(value)}
              >
                {labels[value]}
                {selected ? <span>{t('directionSelected')}</span> : null}
              </button>
            );
          })}
        </div>
        {directionError ? (
          <p className="la-error" role="alert">
            {directionError}
          </p>
        ) : null}
      </fieldset>

      {formError ? (
        <p className="la-error" role="alert">
          {formError}
        </p>
      ) : null}

      <button
        type="submit"
        className="la-btn"
        disabled={!canSubmit || setupMutation.isPending}
      >
        {setupMutation.isPending ? t('finishingSetup') : t('finishSetup')}
      </button>
      <button
        type="button"
        className="la-btn-secondary"
        disabled={logoutMutation.isPending}
        onClick={() => logoutMutation.mutate()}
      >
        {logoutMutation.isPending ? t('loggingOut') : t('logout')}
      </button>
    </form>
  );
}

function readImage(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        resolve(reader.result);
        return;
      }
      reject(new Error('unreadable'));
    };
    reader.onerror = () => reject(reader.error ?? new Error('unreadable'));
    reader.readAsDataURL(file);
  });
}
