'use client';

import { useCallback, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth-gate-actions';
import { LinkButton } from '@/components/link-button';
import { LocaleSwitcher } from '@/components/locale-switcher';
import { usePathname } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useProfileSummaryText,
  useRoleLabel,
} from '@/lib/profile-display-hooks';
import {
  useMeQuery,
  usePasswordResetRequestMutation,
  usePointsQuery,
  useProfileQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import { BadgesPanel } from '@/views/badges-panel';
import { HealthStatus } from '@/views/health-status';
import { Button } from '@heroui/react';

export function PersonalCenter() {
  const t = useTranslations('me');
  const tAuth = useTranslations('auth');
  const apiErrorMessage = useApiErrorMessage();
  const roleLabel = useRoleLabel();
  const profileSummaryText = useProfileSummaryText();
  const pathname = usePathname();
  const [toast, setToast] = useState<string | null>(null);

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const profileQuery = useProfileQuery(authenticated);
  const pointsQuery = usePointsQuery(authenticated);
  const resetRequest = usePasswordResetRequestMutation();
  const [resetNotice, setResetNotice] = useState<string | null>(null);

  const onRecharge = () => {
    showToast(t('rechargeUnavailable'));
  };

  const sessionLoading =
    meQuery.isPending ||
    (authenticated && (profileQuery.isPending || pointsQuery.isPending));

  if (sessionLoading) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-muted">{t('loading')}</p>
      </section>
    );
  }

  const sessionError =
    (meQuery.isError && !isUnauthenticated(meQuery.error)) ||
    (authenticated && (profileQuery.isError || pointsQuery.isError));

  if (sessionError) {
    const err =
      meQuery.error ?? profileQuery.error ?? pointsQuery.error ?? null;
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">{apiErrorMessage(err) || t('loadError')}</p>
        <Button
          className="mt-4"
          variant="secondary"
          onPress={() => {
            void meQuery.refetch();
          }}
        >
          {t('retry')}
        </Button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="mx-auto max-w-7xl py-8">
        <h1 className="text-2xl font-semibold tracking-tight">
          {t('signedOutTitle')}
        </h1>
        <p className="mt-3 text-muted">{t('signedOutBody')}</p>
        <p className="mt-2 text-sm text-muted">{t('signedOutHint')}</p>
        <AuthGateActions returnPath={pathname} className="mt-6" />
        {toast ? (
          <p className="mt-6 text-sm text-muted" role="status">
            {toast}
          </p>
        ) : null}
      </section>
    );
  }

  const me = meQuery.data;
  const profile = profileQuery.data;
  const points = pointsQuery.data;
  if (!me || !profile || !points) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-muted">{t('loading')}</p>
      </section>
    );
  }

  const displayName = me.display_name?.trim() || null;
  const summary = profileSummaryText(profile);

  return (
    <>
      <section className="flex flex-col gap-4 py-8">
        <header>
          <h1 className="text-2xl font-semibold tracking-tight">
            {t('title')}
          </h1>
          <p className="mt-2 text-sm text-muted">
            {displayName
              ? t('greetingNamed', { name: displayName })
              : t('greeting')}
          </p>
        </header>

        <section className="rounded-3xl border border-border bg-surface p-6">
          <h2>{t('accountSection')}</h2>
          <dl className="mt-4 grid gap-3 text-sm">
            <div className="flex justify-between gap-4 border-b border-border py-2">
              <dt className="text-muted">{t('nickname')}</dt>
              <dd>{displayName ?? t('nicknameEmpty')}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-border py-2">
              <dt className="text-muted">{t('userId')}</dt>
              <dd className="font-mono text-xs">{me.user_id}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-border py-2">
              <dt className="text-muted">{t('role')}</dt>
              <dd>{roleLabel(profile.role)}</dd>
            </div>
          </dl>
          <Button
            className="mt-6"
            isDisabled={resetRequest.isPending}
            onPress={() => {
              setResetNotice(null);
              resetRequest.mutate(undefined, {
                onSuccess: () => setResetNotice(tAuth('resetSent')),
                onError: () => setResetNotice(tAuth('resetSendFailed')),
              });
            }}
          >
            {resetRequest.isPending
              ? tAuth('resetSending')
              : tAuth('resetSend')}
          </Button>
          {resetNotice ? (
            <p className="mt-3 text-sm text-muted" role="status">
              {resetNotice}
            </p>
          ) : null}
        </section>

        <section className="rounded-3xl border border-border bg-surface p-6">
          <h2>{t('profileSummary')}</h2>
          {summary ? (
            <p className="mt-3 leading-relaxed text-muted">{summary}</p>
          ) : (
            <p className="mt-3 text-muted">{t('profileEmpty')}</p>
          )}
          <p className="mt-2 text-xs text-muted">
            {t('profileVersion', { version: profile.profile_version ?? 0 })}
          </p>
          <LinkButton className="mt-4" href="/me/profile" variant="secondary">
            {t('openProfile')}
          </LinkButton>
        </section>

        <section className="rounded-3xl border border-border bg-surface p-6">
          <h2>{t('pointsTitle')}</h2>
          <dl className="mt-4 grid grid-cols-2 gap-4">
            <div>
              <dt className="text-sm text-muted">{t('pointsEarned')}</dt>
              <dd className="mt-1 text-2xl">
                {points.earned}
                <span className="ml-1 text-sm text-muted">
                  {t('pointsUnit')}
                </span>
              </dd>
            </div>
            <div>
              <dt className="text-sm text-muted">{t('pointsRemaining')}</dt>
              <dd className="mt-1 text-2xl">
                {points.remaining}
                <span className="ml-1 text-sm text-muted">
                  {t('pointsUnit')}
                </span>
              </dd>
            </div>
          </dl>
          <Button onPress={onRecharge} className="mt-4" variant="secondary">
            {t('recharge')}
          </Button>
        </section>

        <section className="rounded-3xl border border-border bg-surface p-6">
          <h2>{t('settingsLanguage')}</h2>
          <p className="mt-1 text-sm text-muted">{t('settingsLanguageHint')}</p>
          <div className="mt-3">
            <LocaleSwitcher />
          </div>
        </section>

        <section className="rounded-3xl border border-border bg-surface p-6">
          <BadgesPanel enabled={authenticated} />
        </section>

        <section className="rounded-3xl border border-border bg-surface p-6">
          <HealthStatus />
        </section>

        {toast ? (
          <p className="text-sm text-muted" role="status">
            {toast}
          </p>
        ) : null}
      </section>
    </>
  );
}
