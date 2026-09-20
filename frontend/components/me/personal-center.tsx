'use client';

import { useCallback, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { HealthStatus } from '@/components/health-status';
import { LocaleSwitcher } from '@/components/i18n/locale-switcher';
import { BadgesPanel } from '@/components/me/badges-panel';
import { ProfileSetupPanel } from '@/components/profile/profile-setup-panel';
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

export function PersonalCenter() {
  const t = useTranslations('me');
  const tAuth = useTranslations('auth');
  const apiErrorMessage = useApiErrorMessage();
  const roleLabel = useRoleLabel();
  const profileSummaryText = useProfileSummaryText();
  const pathname = usePathname();
  const [panelOpen, setPanelOpen] = useState(false);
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
        <p className="text-[var(--muted)]">{t('loading')}</p>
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
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void meQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="mx-auto max-w-7xl py-8">
        <h1 className="la-account-title">{t('signedOutTitle')}</h1>
        <p className="mt-3 text-[var(--muted)]">{t('signedOutBody')}</p>
        <p className="mt-2 text-sm text-[var(--muted)]">{t('signedOutHint')}</p>
        <AuthGateActions returnPath={pathname} className="mt-6" />
        {toast ? (
          <p className="mt-6 text-sm text-[var(--muted)]" role="status">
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
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  const displayName = me.display_name?.trim() || null;
  const summary = profileSummaryText(profile);

  return (
    <>
      <section className="mx-auto flex max-w-7xl flex-col gap-4 py-8">
        <header>
          <h1 className="la-account-title">{t('title')}</h1>
          <p className="mt-2 text-sm text-[var(--slate)]">
            {displayName
              ? t('greetingNamed', { name: displayName })
              : t('greeting')}
          </p>
        </header>

        <section className="la-card-lg">
          <h2>{t('accountSection')}</h2>
          <dl className="mt-4 grid gap-3 text-sm">
            <div className="flex justify-between gap-4 border-b border-[var(--bone)] py-2">
              <dt className="text-[var(--muted)]">{t('nickname')}</dt>
              <dd>{displayName ?? t('nicknameEmpty')}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-[var(--bone)] py-2">
              <dt className="text-[var(--muted)]">{t('userId')}</dt>
              <dd className="font-mono text-xs">{me.user_id}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-[var(--bone)] py-2">
              <dt className="text-[var(--muted)]">{t('role')}</dt>
              <dd>{roleLabel(profile.role)}</dd>
            </div>
          </dl>
          <button
            type="button"
            className="la-btn mt-6"
            disabled={resetRequest.isPending}
            onClick={() => {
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
          </button>
          {resetNotice ? (
            <p className="mt-3 text-sm text-[var(--slate)]" role="status">
              {resetNotice}
            </p>
          ) : null}
        </section>

        <section className="la-card-lg">
          <h2>{t('profileSummary')}</h2>
          {summary ? (
            <p className="mt-3 leading-relaxed text-[var(--muted)]">
              {summary}
            </p>
          ) : (
            <p className="mt-3 text-[var(--muted)]">{t('profileEmpty')}</p>
          )}
          <p className="mt-2 text-xs text-[var(--muted)]">
            {t('profileVersion', { version: profile.profile_version ?? 0 })}
          </p>
          <button
            type="button"
            className="la-btn-secondary mt-4"
            onClick={() => setPanelOpen(true)}
          >
            {t('openProfile')}
          </button>
        </section>

        <section className="la-card-lg">
          <h2>{t('pointsTitle')}</h2>
          <dl className="mt-4 grid grid-cols-2 gap-4">
            <div>
              <dt className="text-sm text-[var(--muted)]">
                {t('pointsEarned')}
              </dt>
              <dd className="mt-1 text-2xl">
                {points.earned}
                <span className="ml-1 text-sm text-[var(--muted)]">
                  {t('pointsUnit')}
                </span>
              </dd>
            </div>
            <div>
              <dt className="text-sm text-[var(--muted)]">
                {t('pointsRemaining')}
              </dt>
              <dd className="mt-1 text-2xl">
                {points.remaining}
                <span className="ml-1 text-sm text-[var(--muted)]">
                  {t('pointsUnit')}
                </span>
              </dd>
            </div>
          </dl>
          <button
            type="button"
            className="la-btn-secondary mt-4"
            onClick={onRecharge}
          >
            {t('recharge')}
          </button>
        </section>

        <section className="la-card-lg">
          <h2>{t('settingsLanguage')}</h2>
          <p className="mt-1 text-sm text-[var(--muted)]">
            {t('settingsLanguageHint')}
          </p>
          <div className="mt-3">
            <LocaleSwitcher />
          </div>
        </section>

        <section className="la-card-lg">
          <BadgesPanel enabled={authenticated} />
        </section>

        <section className="la-card-lg">
          <HealthStatus />
        </section>

        {toast ? (
          <p className="text-sm text-[var(--muted)]" role="status">
            {toast}
          </p>
        ) : null}
      </section>

      {panelOpen ? (
        <ProfileSetupPanel
          key="profile-setup-open"
          open={panelOpen}
          profile={profile}
          onClose={() => setPanelOpen(false)}
        />
      ) : null}
    </>
  );
}
