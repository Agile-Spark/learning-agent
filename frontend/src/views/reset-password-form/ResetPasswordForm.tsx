'use client';

import { useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { LinkButton } from '@/components/link-button';
import { PasswordField } from '@/components/password-field';
import { PasswordRules } from '@/components/password-rules';
import { getPasswordResetPreview } from '@/lib/api/auth';
import { ApiError } from '@/lib/api/errors';
import { passwordIsValid } from '@/lib/auth/password-policy';
import { usePasswordResetMutation } from '@/lib/query/hooks';
import { passwordResetSubmitSchema } from '@/lib/schemas/me';
import { Alert, Button, Card, Form, Spinner, Typography } from '@heroui/react';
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
      <Card>
        <Card.Header>
          <Card.Title>{t('resetDoneTitle')}</Card.Title>
          <Card.Description>{t('resetDoneBody')}</Card.Description>
        </Card.Header>
        <Card.Footer>
          <LinkButton href="/login">{t('login')}</LinkButton>
        </Card.Footer>
      </Card>
    );
  }

  if (!token || invalid || preview.data === 'invalid') {
    return <InvalidLink />;
  }

  if (preview.isPending) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted" role="status">
        <Spinner size="sm" />
        {t('resetChecking')}
      </p>
    );
  }

  if (preview.isError || preview.data === 'unknown') {
    return (
      <Alert status="danger">
        <Alert.Indicator />
        <Alert.Content>
          <Alert.Title>{t('resetTitle')}</Alert.Title>
          <Alert.Description>{t('resetCheckFailed')}</Alert.Description>
          <Button
            className="mt-3"
            size="sm"
            variant="secondary"
            onPress={() => void preview.refetch()}
          >
            {t('loading')}
          </Button>
        </Alert.Content>
      </Alert>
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
    <Form className="grid gap-4" validationBehavior="aria" onSubmit={onSubmit}>
      <Typography type="h2">{t('resetTitle')}</Typography>
      {formError ? (
        <Alert status="danger">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>{formError}</Alert.Description>
          </Alert.Content>
        </Alert>
      ) : null}
      <PasswordField
        name="password"
        label={t('password')}
        value={password}
        autoComplete="new-password"
        disabled={resetMutation.isPending}
        onChange={setPassword}
      />
      <PasswordField
        name="password_confirmation"
        label={t('passwordAgain')}
        value={confirm}
        autoComplete="new-password"
        disabled={resetMutation.isPending}
        invalid={Boolean(confirmError)}
        error={confirmError}
        onChange={setConfirm}
      />
      <PasswordRules password={password} includeSame />
      <Button
        type="submit"
        isDisabled={!canSubmit}
        isPending={resetMutation.isPending}
      >
        {resetMutation.isPending ? t('resetSaving') : t('resetSave')}
      </Button>
    </Form>
  );
}

function InvalidLink() {
  const t = useTranslations('auth');
  return (
    <Card>
      <Card.Header>
        <Card.Title>{t('resetInvalidTitle')}</Card.Title>
        <Card.Description>{t('resetInvalidBody')}</Card.Description>
      </Card.Header>
      <Card.Footer>
        <LinkButton href="/login">{t('login')}</LinkButton>
      </Card.Footer>
    </Card>
  );
}
