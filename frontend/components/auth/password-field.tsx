'use client';

import { useId, useState } from 'react';
import { useTranslations } from 'next-intl';

export function PasswordField({
  id,
  label,
  value,
  autoComplete,
  disabled,
  invalid,
  error,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  autoComplete: string;
  disabled?: boolean;
  invalid?: boolean;
  error?: string | null;
  onChange: (value: string) => void;
}) {
  const t = useTranslations('auth');
  const errorId = useId();
  const [visible, setVisible] = useState(false);

  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <label htmlFor={id} className="la-label">
          {label}
        </label>
        <button
          type="button"
          className="la-link"
          onClick={() => setVisible((current) => !current)}
        >
          {visible ? t('hidePassword') : t('showPassword')}
        </button>
      </div>
      <input
        id={id}
        className="la-input"
        type={visible ? 'text' : 'password'}
        autoComplete={autoComplete}
        value={value}
        disabled={disabled}
        aria-invalid={invalid || undefined}
        aria-describedby={error ? errorId : undefined}
        onChange={(event) => onChange(event.target.value)}
      />
      {error ? (
        <p id={errorId} className="la-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
