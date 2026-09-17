'use client';

import { useCallback, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { HealthStatus } from '@/components/health-status';
import { LocaleSwitcher } from '@/components/i18n/locale-switcher';
import { BadgesPanel } from '@/components/me/badges-panel';
import { ProfileSetupPanel } from '@/components/profile/profile-setup-panel';
import { Link, usePathname } from '@/i18n/navigation';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useProfileSummaryText,
  useRoleLabel,
} from '@/lib/profile-display-hooks';
import {
  useLogoutMutation,
  useMeQuery,
  usePointsQuery,
  useProfileQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';

export function PersonalCenter() {
  const t = useTranslations('me');
  const tRoot = useTranslations();
  const apiErrorMessage = useApiErrorMessage();
  const roleLabel = useRoleLabel();
  const profileSummaryText = useProfileSummaryText();
  const pathname = usePathname();
  const [panelOpen, setPanelOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [langFocus, setLangFocus] = useState(false);

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const profileQuery = useProfileQuery(authenticated);
  const pointsQuery = usePointsQuery(authenticated);
  const logoutMutation = useLogoutMutation();

  const actionBusy = logoutMutation.isPending ? 'logout' : null;

  const onLogout = () => {
    logoutMutation.mutate(undefined, {
      onSuccess: () => {
        setPanelOpen(false);
        showToast(t('logoutDone'));
      },
      onError: (err) => {
        showToast(apiErrorMessage(err));
      },
    });
  };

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
      <section className="grid gap-8 py-12 md:grid-cols-[1.4fr_1fr]">
        <div>
          <p className="mb-3 text-sm tracking-[.25em] text-[var(--accent)] uppercase">
            {tRoot('subtitle')}
          </p>
          <h1 className="max-w-xl text-5xl leading-tight">
            {t('signedOutTitle')}
          </h1>
          <p className="mt-6 max-w-lg text-[var(--muted)]">
            {t('signedOutBody')}
          </p>
          <p className="mt-3 max-w-lg text-sm text-[var(--muted)]">
            {t('signedOutHint')}
          </p>
          <AuthGateActions returnPath={pathname} className="mt-8" />
          {toast ? (
            <p className="mt-6 text-sm text-[var(--muted)]" role="status">
              {toast}
            </p>
          ) : null}
        </div>
        <div className="rounded-3xl bg-white p-7 shadow-sm">
          <h2 className="text-xl">{t('title')}</h2>
          <p className="mt-3 text-[var(--muted)]">{t('profileEmpty')}</p>
          <div className="mt-6 border-t pt-4">
            <p className="text-sm font-medium">{t('settingsLanguage')}</p>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {t('settingsLanguageHint')}
            </p>
            <div
              className={`mt-3 inline-block rounded-lg p-1 ${langFocus ? 'ring-2 ring-[var(--accent)]' : ''}`}
            >
              <LocaleSwitcher />
            </div>
            <button
              type="button"
              className="mt-3 block text-sm underline"
              onClick={() => setLangFocus(true)}
            >
              {t('settingsLanguage')}
            </button>
          </div>
          <div className="mt-8 border-t pt-4">
            <HealthStatus />
          </div>
        </div>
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
      <section className="grid gap-8 py-12 md:grid-cols-[1.4fr_1fr]">
        <div>
          <p className="mb-3 text-sm tracking-[.25em] text-[var(--accent)] uppercase">
            {tRoot('subtitle')}
          </p>
          <h1 className="max-w-xl text-5xl leading-tight">
            {displayName
              ? t('greetingNamed', { name: displayName })
              : t('greeting')}
            <br />
            {t('tagline')}
          </h1>
          <dl className="mt-8 grid max-w-md gap-3 text-sm">
            <div className="flex justify-between gap-4 border-b border-black/8 py-2">
              <dt className="text-[var(--muted)]">{t('nickname')}</dt>
              <dd>{displayName ?? t('nicknameEmpty')}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-black/8 py-2">
              <dt className="text-[var(--muted)]">{t('userId')}</dt>
              <dd className="font-mono text-xs">{me.user_id}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-black/8 py-2">
              <dt className="text-[var(--muted)]">{t('role')}</dt>
              <dd>{roleLabel(profile.role)}</dd>
            </div>
          </dl>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              className="rounded-full bg-[var(--accent)] px-5 py-3 text-white"
              href="/goals"
            >
              {t('viewGoals')}
            </Link>
            <Link
              className="rounded-full border border-black/15 px-5 py-3"
              href="/practices"
            >
              {t('viewPractices')}
            </Link>
            <button
              type="button"
              className="rounded-full border border-black/15 px-5 py-3 disabled:opacity-50"
              onClick={onLogout}
              disabled={actionBusy !== null}
            >
              {actionBusy === 'logout' ? t('loggingOut') : t('logout')}
            </button>
          </div>
          {toast ? (
            <p className="mt-6 text-sm text-[var(--muted)]" role="status">
              {toast}
            </p>
          ) : null}
        </div>

        <div className="grid gap-5">
          <div className="rounded-3xl bg-white p-7 shadow-sm">
            <h2 className="text-xl">{t('profileSummary')}</h2>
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
              className="mt-6 rounded-full border border-black/15 px-4 py-2"
              onClick={() => setPanelOpen(true)}
            >
              {t('openProfile')}
            </button>
          </div>

          <div className="rounded-3xl bg-white p-7 shadow-sm">
            <h2 className="text-xl">{t('pointsTitle')}</h2>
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
              className="mt-6 rounded-full border border-black/15 px-4 py-2"
              onClick={onRecharge}
            >
              {t('recharge')}
            </button>
          </div>

          <div className="rounded-3xl bg-white p-7 shadow-sm">
            <p className="text-sm font-medium">{t('settingsLanguage')}</p>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {t('settingsLanguageHint')}
            </p>
            <div className="mt-3">
              <LocaleSwitcher />
            </div>
          </div>

          <BadgesPanel enabled={authenticated} />

          <div className="rounded-3xl bg-white px-7 py-5 shadow-sm">
            <HealthStatus />
          </div>
        </div>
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
