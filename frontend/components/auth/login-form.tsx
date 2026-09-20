'use client';

import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { PasswordField } from '@/components/auth/password-field';
import { useRouter } from '@/i18n/navigation';
import { ApiError } from '@/lib/api/errors';
import { sanitizeNextPath } from '@/lib/auth/safe-next';
import {
  useEmailCodeMutation,
  useEmailCodeVerifyMutation,
  useLoginMutation,
  useMeQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import {
  emailCodeRequestSchema,
  isSetupComplete,
  loginRequestSchema,
} from '@/lib/schemas/me';

type Mode = 'password' | 'code' | 'register' | 'registered';

export function LoginForm() {
  const t = useTranslations('auth');
  const tErrors = useTranslations('errors');
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = useMemo(
    () => sanitizeNextPath(searchParams.get('next')),
    [searchParams]
  );
  const registerRequested = searchParams.get('step') === 'register';

  const meQuery = useMeQuery();
  const loginMutation = useLoginMutation();
  const sendCode = useEmailCodeMutation();
  const verifyCode = useEmailCodeVerifyMutation();

  const [mode, setMode] = useState<Mode>(
    registerRequested ? 'register' : 'password'
  );
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [codeSent, setCodeSent] = useState(false);
  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [codeError, setCodeError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (registerRequested) {
      setMode('register');
    }
  }, [registerRequested]);

  const goAfterSession = (setupComplete: boolean) => {
    router.replace(setupComplete ? nextPath : '/setup');
  };

  useEffect(() => {
    if (meQuery.isSuccess && meQuery.data) {
      goAfterSession(isSetupComplete(meQuery.data));
    }
    // Redirect once the session is known.
  }, [meQuery.isSuccess, meQuery.data]);

  const openRegister = () => {
    setMode('register');
    setCode('');
    setCodeSent(false);
    setFormError(null);
    setCodeError(null);
    const params = new URLSearchParams();
    params.set('step', 'register');
    if (nextPath !== '/') {
      params.set('next', nextPath);
    }
    router.replace(`/login?${params.toString()}`);
  };

  const openLogin = (nextMode: 'password' | 'code' = 'password') => {
    setMode(nextMode);
    setCode('');
    setCodeSent(false);
    setFormError(null);
    setCodeError(null);
    setPassword('');
    const params = new URLSearchParams();
    if (nextPath !== '/') {
      params.set('next', nextPath);
    }
    const query = params.toString();
    router.replace(query ? `/login?${query}` : '/login');
  };

  const validateEmail = () => {
    const parsed = emailCodeRequestSchema.safeParse({
      email,
      scene: 'login',
    });
    if (parsed.success) {
      setEmailError(null);
      return parsed.data.email;
    }
    setEmailError(email.trim() === '' ? t('emailRequired') : t('emailInvalid'));
    return null;
  };

  const onPasswordSubmit = (event: React.SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    const parsed = loginRequestSchema.safeParse({ email, password });
    if (!parsed.success) {
      const nextEmail = parsed.error.issues.some(
        (issue) => issue.path[0] === 'email'
      );
      const nextPassword = parsed.error.issues.some(
        (issue) => issue.path[0] === 'password'
      );
      setEmailError(
        nextEmail
          ? email.trim() === ''
            ? t('emailRequired')
            : t('emailInvalid')
          : null
      );
      setPasswordError(nextPassword ? t('passwordRequired') : null);
      return;
    }
    setEmailError(null);
    setPasswordError(null);
    loginMutation.mutate(parsed.data, {
      onSuccess: (me) => {
        goAfterSession(isSetupComplete(me));
      },
      onError: (err) => {
        setPassword('');
        if (err instanceof ApiError && err.code === 'ACCOUNT_DISABLED') {
          setFormError(tErrors('accountDisabled'));
          return;
        }
        if (err instanceof ApiError && err.status === 401) {
          setFormError(t('incorrect'));
          return;
        }
        setFormError(t('requestFailed'));
      },
    });
  };

  const onSendCode = (scene: 'login' | 'register') => {
    setFormError(null);
    setCodeError(null);
    const address = validateEmail();
    if (!address) {
      return;
    }
    sendCode.mutate(
      { email: address, scene },
      {
        onSuccess: () => {
          setCodeSent(true);
          setCode('');
        },
        onError: () => {
          setCodeSent(false);
          setFormError(t('sendFailed'));
        },
      }
    );
  };

  const onVerify = (scene: 'login' | 'register') => {
    setFormError(null);
    const address = validateEmail();
    if (!address) {
      return;
    }
    if (!/^\d{6}$/.test(code.trim())) {
      setCodeError(code.trim() === '' ? t('codeInvalid') : t('codeInvalid'));
      return;
    }
    setCodeError(null);
    verifyCode.mutate(
      { email: address, scene, code: code.trim() },
      {
        onSuccess: (me) => {
          goAfterSession(isSetupComplete(me));
        },
        onError: (err) => {
          if (
            scene === 'register' &&
            err instanceof ApiError &&
            err.code === 'EMAIL_ALREADY_REGISTERED'
          ) {
            setMode('registered');
            return;
          }
          if (
            err instanceof ApiError &&
            (err.status === 401 || err.status === 400)
          ) {
            setCodeError(t('codeInvalid'));
            return;
          }
          setFormError(t('requestFailed'));
        },
      }
    );
  };

  if (meQuery.isSuccess) {
    return (
      <p className="la-account text-sm text-[var(--slate)]" role="status">
        {t('loading')}
      </p>
    );
  }

  const sessionLoading =
    meQuery.isPending || (meQuery.isError && !isUnauthenticated(meQuery.error));
  if (sessionLoading && !meQuery.isError) {
    return (
      <p className="la-account text-sm text-[var(--slate)]" role="status">
        {t('loading')}
      </p>
    );
  }

  if (mode === 'registered') {
    return (
      <section className="la-account la-card-lg">
        <h1 className="la-account-title">{t('emailAlreadyTitle')}</h1>
        <p className="mt-3 text-base text-[var(--ink)]">
          {t('emailAlreadyBody')}
        </p>
        <button
          type="button"
          className="la-btn mt-6"
          onClick={() => openLogin('password')}
        >
          {t('goLoginAction')}
        </button>
      </section>
    );
  }

  const busy =
    loginMutation.isPending || sendCode.isPending || verifyCode.isPending;
  const registerMode = mode === 'register';
  const title = registerMode ? t('registerTitle') : t('loginTitle');

  return (
    <section className="la-account">
      <h1 className="la-account-title">{title}</h1>
      {registerMode ? (
        <p className="mt-3 text-sm text-[var(--slate)]">
          {codeSent ? t('codeSent') : '1 / 2'}
        </p>
      ) : (
        <div
          className="mt-4 flex flex-wrap gap-2"
          role="group"
          aria-label={title}
        >
          <button
            type="button"
            className="la-btn-nav"
            aria-pressed={mode === 'password'}
            onClick={() => openLogin('password')}
          >
            {t('passwordLogin')}
          </button>
          <button
            type="button"
            className="la-btn-nav"
            aria-pressed={mode === 'code'}
            onClick={() => {
              setMode('code');
              setFormError(null);
              setPasswordError(null);
            }}
          >
            {t('codeLogin')}
          </button>
        </div>
      )}

      <form
        className="mt-6 grid gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (registerMode) {
            if (!codeSent) {
              onSendCode('register');
            } else {
              onVerify('register');
            }
            return;
          }
          if (mode === 'code') {
            if (!codeSent) {
              onSendCode('login');
            } else {
              onVerify('login');
            }
            return;
          }
          onPasswordSubmit(event);
        }}
      >
        {formError ? (
          <p className="la-error" role="alert">
            {formError}
          </p>
        ) : null}

        <div>
          <label htmlFor="auth-email" className="la-label">
            {t('email')}
          </label>
          <input
            id="auth-email"
            name="email"
            type="email"
            autoComplete="email"
            className="la-input"
            placeholder={t('emailPlaceholder')}
            value={email}
            disabled={busy || (codeSent && registerMode)}
            aria-invalid={Boolean(emailError)}
            aria-describedby={emailError ? 'auth-email-error' : undefined}
            onChange={(event) => setEmail(event.target.value)}
          />
          {emailError ? (
            <p id="auth-email-error" className="la-error" role="alert">
              {emailError}
            </p>
          ) : null}
        </div>

        {mode === 'password' ? (
          <PasswordField
            id="auth-password"
            label={t('password')}
            value={password}
            autoComplete="current-password"
            disabled={busy}
            invalid={Boolean(passwordError)}
            error={passwordError}
            onChange={setPassword}
          />
        ) : null}

        {codeSent && mode !== 'password' ? (
          <div>
            <p className="text-sm text-[var(--slate)]">{t('codeSent')}</p>
            <label htmlFor="auth-code" className="la-label mt-3">
              {t('code')}
            </label>
            <input
              id="auth-code"
              name="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              className="la-input"
              placeholder={t('codePlaceholder')}
              value={code}
              disabled={busy}
              aria-invalid={Boolean(codeError)}
              aria-describedby={codeError ? 'auth-code-error' : undefined}
              onChange={(event) => setCode(event.target.value)}
            />
            {codeError ? (
              <p id="auth-code-error" className="la-error" role="alert">
                {codeError}
              </p>
            ) : null}
          </div>
        ) : null}

        <button type="submit" className="la-btn" disabled={busy}>
          {busy
            ? mode === 'password'
              ? t('loggingIn')
              : codeSent
                ? registerMode
                  ? t('verifying')
                  : t('loggingIn')
                : t('sendingCode')
            : mode === 'password'
              ? t('submitLogin')
              : codeSent
                ? registerMode
                  ? t('verify')
                  : t('submitLogin')
                : registerMode
                  ? t('sendCode')
                  : t('getCode')}
        </button>

        {registerMode ? (
          <button
            type="button"
            className="la-link justify-self-start"
            onClick={() => {
              if (codeSent) {
                setCodeSent(false);
                setCode('');
                setCodeError(null);
                return;
              }
              openLogin('password');
            }}
          >
            {codeSent ? t('backToEmail') : t('backToLogin')}
          </button>
        ) : (
          <button
            type="button"
            className="la-link justify-self-start"
            onClick={openRegister}
          >
            {t('register')}
          </button>
        )}
      </form>
    </section>
  );
}
