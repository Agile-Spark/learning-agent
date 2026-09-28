'use client';

import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { LoadingBox } from '@/components';
import { PasswordField } from '@/components/password-field';
import { useIsMounted } from '@/hooks/use-is-mounted';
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
import {
  Alert,
  Button,
  Description,
  FieldError,
  Form,
  Input,
  Label,
  Tabs,
  TextField,
} from '@heroui/react';

type Mode = 'password' | 'code' | 'register' | 'registered';

export function LoginForm({
  entry = 'login',
  appearance = 'default',
}: {
  entry?: 'login' | 'register';
  appearance?: 'default' | 'clerk';
}) {
  const t = useTranslations('auth');
  const tErrors = useTranslations('errors');
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = useMemo(
    () => sanitizeNextPath(searchParams.get('next')),
    [searchParams]
  );
  const registerRequested =
    entry === 'register' || searchParams.get('step') === 'register';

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
  const isMounted = useIsMounted();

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

  const withNext = (path: string) => {
    if (nextPath === '/') {
      return path;
    }
    const params = new URLSearchParams({ next: nextPath });
    return `${path}?${params.toString()}`;
  };

  const openRegister = () => {
    setMode('register');
    setCode('');
    setCodeSent(false);
    setFormError(null);
    setCodeError(null);
    router.replace(withNext('/register'));
  };

  const openLogin = (nextMode: 'password' | 'code' = 'password') => {
    setMode(nextMode);
    setCode('');
    setCodeSent(false);
    setFormError(null);
    setCodeError(null);
    setPassword('');
    router.replace(withNext('/login'));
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

  const onPasswordSubmit = () => {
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
      setCodeError(t('codeInvalid'));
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

  if (!isMounted) {
    return <LoadingBox label={t('loading')} />;
  }

  if (meQuery.isSuccess) {
    return <LoadingBox label={t('loading')} />;
  }

  const sessionLoading =
    meQuery.isPending || (meQuery.isError && !isUnauthenticated(meQuery.error));
  if (sessionLoading && !meQuery.isError) {
    return <LoadingBox label={t('loading')} />;
  }

  if (mode === 'registered') {
    return (
      <div className="grid gap-4">
        <Alert status="warning">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>{t('emailAlreadyTitle')}</Alert.Title>
            <Alert.Description>{t('emailAlreadyBody')}</Alert.Description>
          </Alert.Content>
        </Alert>
        <Button onPress={() => openLogin('password')}>
          {t('goLoginAction')}
        </Button>
      </div>
    );
  }

  const busy =
    loginMutation.isPending || sendCode.isPending || verifyCode.isPending;
  const registerMode = mode === 'register';

  return (
    <>
      <Form
        className="grid gap-4"
        validationBehavior="aria"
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
          onPasswordSubmit();
        }}
      >
        {registerMode ? (
          <p className="text-sm text-muted">
            {codeSent ? t('codeSent') : '1 / 2'}
          </p>
        ) : (
          <Tabs
            className="w-full"
            selectedKey={mode}
            onSelectionChange={(key) => {
              if (key === 'password') {
                openLogin('password');
                return;
              }
              if (key === 'code') {
                setMode('code');
                setFormError(null);
                setPasswordError(null);
              }
            }}
          >
            <Tabs.ListContainer className="rounded-md">
              <Tabs.List aria-label={t('loginTitle')}>
                <Tabs.Tab id="password">
                  {t('passwordLogin')}
                  <Tabs.Indicator className="rounded-md" />
                </Tabs.Tab>
                <Tabs.Tab id="code">
                  {t('codeLogin')}
                  <Tabs.Indicator className="rounded-md" />
                </Tabs.Tab>
              </Tabs.List>
            </Tabs.ListContainer>
          </Tabs>
        )}

        <div className="flex min-h-42 flex-col gap-4">
          {formError ? (
            <Alert status="danger">
              <Alert.Indicator />
              <Alert.Content>
                <Alert.Description>{formError}</Alert.Description>
              </Alert.Content>
            </Alert>
          ) : null}

          <TextField
            fullWidth
            name="email"
            type="email"
            isInvalid={Boolean(emailError)}
            isDisabled={busy || (codeSent && registerMode)}
            value={email}
            onChange={setEmail}
          >
            <Label>{t('email')}</Label>
            <Input autoComplete="email" placeholder={t('emailPlaceholder')} />
            {emailError ? <FieldError>{emailError}</FieldError> : null}
          </TextField>

          {mode === 'password' ? (
            <PasswordField
              name="password"
              label={t('password')}
              value={password}
              autoComplete="current-password"
              disabled={busy}
              invalid={Boolean(passwordError)}
              error={passwordError}
              onChange={setPassword}
            />
          ) : null}

          {mode !== 'password' ? (
            <TextField
              fullWidth
              name="code"
              isInvalid={Boolean(codeError)}
              isDisabled={busy}
              value={code}
              onChange={setCode}
            >
              <Label>{t('code')}</Label>
              <Input
                inputMode="numeric"
                autoComplete="one-time-code"
                placeholder={t('codePlaceholder')}
              />
              <Description>{t('codeSent')}</Description>
              {codeError ? <FieldError>{codeError}</FieldError> : null}
            </TextField>
          ) : null}
        </div>

        <Button
          type="submit"
          fullWidth
          isPending={busy}
          className={'rounded-md'}
        >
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
        </Button>

        {appearance === 'clerk' && !registerMode ? null : registerMode ? (
          <Button
            variant="ghost"
            size="sm"
            className="h-auto min-h-0 p-0 text-xs font-medium"
            onPress={() => {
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
          </Button>
        ) : (
          <Button variant="ghost" onPress={openRegister}>
            {t('register')}
          </Button>
        )}
      </Form>
      {appearance === 'clerk' && !registerMode ? (
        <Description>
          {t('noAccount')}{' '}
          <Button
            className="h-auto min-h-0 p-0 text-xs font-medium"
            size="sm"
            variant="ghost"
            onPress={openRegister}
          >
            {t('goRegister')}
          </Button>
        </Description>
      ) : null}
    </>
  );
}
