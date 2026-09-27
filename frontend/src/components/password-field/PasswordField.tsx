'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { Eye, EyeSlash } from '@gravity-ui/icons';
import {
  Button,
  FieldError,
  InputGroup,
  Label,
  TextField,
} from '@heroui/react';

export function PasswordField({
  name,
  label,
  value,
  autoComplete,
  disabled,
  invalid,
  error,
  onChange,
}: {
  name: string;
  label: string;
  value: string;
  autoComplete: string;
  disabled?: boolean;
  invalid?: boolean;
  error?: string | null;
  onChange: (value: string) => void;
}) {
  const t = useTranslations('auth');
  const [visible, setVisible] = useState(false);

  return (
    <TextField
      fullWidth
      name={name}
      isInvalid={Boolean(invalid || error)}
      isDisabled={disabled}
      value={value}
      onChange={onChange}
    >
      <Label>{label}</Label>
      <InputGroup fullWidth>
        <InputGroup.Input
          type={visible ? 'text' : 'password'}
          autoComplete={autoComplete}
        />
        <InputGroup.Suffix>
          <Button
            isIconOnly
            size="sm"
            variant="ghost"
            aria-label={visible ? t('hidePassword') : t('showPassword')}
            onPress={() => setVisible((current) => !current)}
          >
            {visible ? (
              <EyeSlash className="size-4" />
            ) : (
              <Eye className="size-4" />
            )}
          </Button>
        </InputGroup.Suffix>
      </InputGroup>
      {error ? <FieldError>{error}</FieldError> : null}
    </TextField>
  );
}
