'use client';

import { useTranslations } from 'next-intl';
import {
  type PasswordChecks,
  passwordChecks,
} from '@/lib/auth/password-policy';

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
    <ul className="mt-3 grid gap-2">
      {RULES.map((rule) => {
        const met = rule === 'digit' ? true : checks[rule];
        return (
          <li key={rule} className="flex items-start gap-2 text-sm">
            <span aria-hidden="true" className="mt-0.5 text-[var(--signal)]">
              {met ? '✓' : '○'}
            </span>
            <span
              className={
                met ? 'font-medium text-[var(--ink)]' : 'text-[var(--slate)]'
              }
            >
              {labels[rule]}
              <span className="sr-only">
                {met ? t('ruleMet') : t('ruleUnmet')}
              </span>
              <span aria-hidden="true">
                {' '}
                {met ? t('ruleMet') : t('ruleUnmet')}
              </span>
            </span>
          </li>
        );
      })}
      {includeSame ? (
        <li className="text-sm text-[var(--slate)]">{t('resetSame')}</li>
      ) : null}
    </ul>
  );
}
