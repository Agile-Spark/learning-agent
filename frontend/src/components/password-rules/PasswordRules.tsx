'use client';

import { useTranslations } from 'next-intl';
import {
  type PasswordChecks,
  passwordChecks,
} from '@/lib/auth/password-policy';
import { Chip } from '@heroui/react';

const RULES: Array<keyof PasswordChecks | 'digit'> = [
  'length',
  'upper',
  'lower',
  'special',
  'digit',
];

export function PasswordRules({
  password,
  includeSame = false,
}: {
  password: string;
  includeSame?: boolean;
}) {
  const t = useTranslations('auth');
  const checks = passwordChecks(password);
  const labels: Record<string, string> = {
    length: t('ruleLength'),
    upper: t('ruleUpper'),
    lower: t('ruleLower'),
    special: t('ruleSpecial'),
    digit: t('ruleNoDigit'),
  };

  return (
    <ul className="grid gap-2">
      {RULES.map((rule) => {
        const met = rule === 'digit' ? true : checks[rule];
        return (
          <li key={rule} className="flex items-center gap-2 text-sm">
            <Chip size="sm" color={met ? 'success' : 'default'} variant="soft">
              {met ? t('ruleMet') : t('ruleUnmet')}
            </Chip>
            <span className={met ? 'text-foreground' : 'text-muted'}>
              {labels[rule]}
            </span>
          </li>
        );
      })}
      {includeSame ? (
        <li className="text-sm text-muted">{t('resetSame')}</li>
      ) : null}
    </ul>
  );
}
