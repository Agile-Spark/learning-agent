'use client';

import { useMemo, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { PasswordField } from '@/components/password-field';
import { PasswordRules } from '@/components/password-rules';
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
import {
  Alert,
  Avatar,
  Button,
  Card,
  FieldError,
  Fieldset,
  Form,
  Input,
  Label,
  Spinner,
  TextField,
  ToggleButton,
  Typography,
} from '@heroui/react';

export function SetupForm() {
  const t = useTranslations('auth');
  const tGate = useTranslations('gate');
  const router = useRouter();
  const meQuery = useMeQuery();
  const setupMutation = useSetupMutation();
  const logoutMutation = useLogoutMutation();
  const fileRef = useRef<HTMLInputElement>(null);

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
    return <PendingStatus label={t('loading')} />;
  }

  if (!meQuery.isSuccess || isUnauthenticated(meQuery.error)) {
    return (
      <Card>
        <Card.Header>
          <Card.Title>{tGate('goalsTitle')}</Card.Title>
          <Card.Description>{tGate('goalsBody')}</Card.Description>
        </Card.Header>
        <Card.Footer>
          <Button onPress={() => router.push('/login')}>{t('login')}</Button>
        </Card.Footer>
      </Card>
    );
  }

  if (isSetupComplete(meQuery.data)) {
    router.replace('/');
    return <PendingStatus label={t('loading')} />;
  }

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
    <Form
      className="grid max-w-xl gap-5"
      validationBehavior="aria"
      onSubmit={onSubmit}
    >
      <div>
        <Typography type="h1">{t('setupTitle')}</Typography>
        <p className="mt-2 text-sm text-muted">{t('setupHint')}</p>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <Avatar size="lg">
          {avatarUrl ? <Avatar.Image alt="" src={avatarUrl} /> : null}
          <Avatar.Fallback>{initial}</Avatar.Fallback>
        </Avatar>
        <div>
          <p className="text-sm font-medium">{t('avatar')}</p>
          <p className="mt-1 text-sm text-muted">{t('avatarOptional')}</p>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <Button
              variant="secondary"
              onPress={() => fileRef.current?.click()}
            >
              {t('chooseAvatar')}
            </Button>
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              className="sr-only"
              onChange={(event) => {
                void onAvatar(event.target.files?.[0]);
              }}
            />
            {avatarUrl ? (
              <Button
                variant="ghost"
                onPress={() => {
                  setAvatarUrl(null);
                  setAvatarError(null);
                }}
              >
                {t('avatarDefault')}
              </Button>
            ) : null}
          </div>
          {avatarError ? (
            <Alert status="danger" className="mt-2">
              <Alert.Indicator />
              <Alert.Content>
                <Alert.Description>{avatarError}</Alert.Description>
              </Alert.Content>
            </Alert>
          ) : null}
        </div>
      </div>

      <TextField
        fullWidth
        name="nickname"
        isInvalid={Boolean(nicknameError)}
        isDisabled={setupMutation.isPending}
        value={nickname}
        onChange={setNickname}
      >
        <Label>{t('nickname')}</Label>
        <Input autoComplete="nickname" placeholder={t('nicknamePlaceholder')} />
        {nicknameError ? <FieldError>{nicknameError}</FieldError> : null}
      </TextField>

      <PasswordField
        name="password"
        label={t('password')}
        value={password}
        autoComplete="new-password"
        disabled={setupMutation.isPending}
        onChange={setPassword}
      />
      <PasswordField
        name="password_confirmation"
        label={t('passwordAgain')}
        value={confirm}
        autoComplete="new-password"
        disabled={setupMutation.isPending}
        invalid={Boolean(confirmError)}
        error={confirmError}
        onChange={setConfirm}
      />
      <PasswordRules password={password} />

      <Fieldset>
        <Label>{t('directions')}</Label>
        <div className="mt-3 flex flex-wrap gap-2">
          {TECH_DIRECTIONS.map((value) => {
            const selected = directions.includes(value);
            return (
              <ToggleButton
                key={value}
                isSelected={selected}
                onChange={(isSelected) => {
                  setDirections((current) =>
                    isSelected
                      ? [...current, value]
                      : current.filter((item) => item !== value)
                  );
                  setDirectionError(null);
                }}
              >
                {labels[value]}
                {selected ? ` · ${t('directionSelected')}` : ''}
              </ToggleButton>
            );
          })}
        </div>
        {directionError ? <FieldError>{directionError}</FieldError> : null}
      </Fieldset>

      {formError ? (
        <Alert status="danger">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>{formError}</Alert.Description>
          </Alert.Content>
        </Alert>
      ) : null}

      <Button
        type="submit"
        isDisabled={!canSubmit}
        isPending={setupMutation.isPending}
      >
        {setupMutation.isPending ? t('finishingSetup') : t('finishSetup')}
      </Button>
      <Button
        type="button"
        variant="secondary"
        isPending={logoutMutation.isPending}
        onPress={() => logoutMutation.mutate()}
      >
        {logoutMutation.isPending ? t('loggingOut') : t('logout')}
      </Button>
    </Form>
  );
}

function PendingStatus({ label }: { label: string }) {
  return (
    <p className="flex items-center gap-2 text-sm text-muted" role="status">
      <Spinner size="sm" />
      {label}
    </p>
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
