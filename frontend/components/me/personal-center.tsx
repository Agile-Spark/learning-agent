'use client';

import { useCallback, useState } from 'react';
import Link from 'next/link';
import { HealthStatus } from '@/components/health-status';
import { BadgesPanel } from '@/components/me/badges-panel';
import { ProfileSetupPanel } from '@/components/profile/profile-setup-panel';
import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import { profileSummaryText, roleLabel } from '@/lib/profile-display';
import {
  useDevLoginMutation,
  useLogoutMutation,
  useMeQuery,
  usePointsQuery,
  useProfileQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';

function isDevLoginEnabled(): boolean {
  if (process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN === 'true') {
    return true;
  }
  return process.env.NODE_ENV === 'development';
}

export function PersonalCenter() {
  const [panelOpen, setPanelOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const showDevLogin = isDevLoginEnabled();

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const profileQuery = useProfileQuery(authenticated);
  const pointsQuery = usePointsQuery(authenticated);
  const loginMutation = useDevLoginMutation();
  const logoutMutation = useLogoutMutation();

  const actionBusy = loginMutation.isPending
    ? 'login'
    : logoutMutation.isPending
      ? 'logout'
      : null;

  const onDevLogin = () => {
    loginMutation.mutate(
      { display_name: '本地学习者' },
      {
        onError: (err) => {
          showToast(userMessageFromApiError(err));
        },
      }
    );
  };

  const onLogout = () => {
    logoutMutation.mutate(undefined, {
      onSuccess: () => {
        setPanelOpen(false);
        showToast(copy.me.logoutDone);
      },
      onError: (err) => {
        showToast(userMessageFromApiError(err));
      },
    });
  };

  const onRecharge = () => {
    showToast(copy.me.rechargeUnavailable);
  };

  const sessionLoading =
    meQuery.isPending ||
    (authenticated && (profileQuery.isPending || pointsQuery.isPending));

  if (sessionLoading) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{copy.me.loading}</p>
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
        <p className="text-red-800">
          {userMessageFromApiError(err) || copy.me.loadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void meQuery.refetch();
          }}
        >
          {copy.me.retry}
        </button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="grid gap-8 py-12 md:grid-cols-[1.4fr_1fr]">
        <div>
          <p className="mb-3 text-sm tracking-[.25em] text-[var(--accent)] uppercase">
            {copy.subtitle}
          </p>
          <h1 className="max-w-xl text-5xl leading-tight">
            {copy.me.signedOutTitle}
          </h1>
          <p className="mt-6 max-w-lg text-[var(--muted)]">
            {copy.me.signedOutBody}
          </p>
          {showDevLogin ? (
            <p className="mt-3 max-w-lg text-sm text-[var(--muted)]">
              {copy.me.signedOutHint}
            </p>
          ) : null}
          <div className="mt-8 flex flex-wrap gap-3">
            {showDevLogin ? (
              <button
                type="button"
                className="rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
                onClick={onDevLogin}
                disabled={actionBusy !== null}
              >
                {actionBusy === 'login' ? copy.me.loggingIn : copy.me.devLogin}
              </button>
            ) : null}
            <Link
              className="rounded-full border border-black/15 px-5 py-3"
              href="/goals"
            >
              {copy.me.viewGoals}
            </Link>
          </div>
          {toast ? (
            <p className="mt-6 text-sm text-[var(--muted)]" role="status">
              {toast}
            </p>
          ) : null}
        </div>
        <div className="rounded-3xl bg-white p-7 shadow-sm">
          <h2 className="text-xl">{copy.me.title}</h2>
          <p className="mt-3 text-[var(--muted)]">{copy.me.profileEmpty}</p>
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
        <p className="text-[var(--muted)]">{copy.me.loading}</p>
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
            {copy.subtitle}
          </p>
          <h1 className="max-w-xl text-5xl leading-tight">
            {displayName
              ? copy.me.greetingNamed(displayName)
              : copy.me.greeting}
            <br />
            {copy.me.tagline}
          </h1>
          <dl className="mt-8 grid max-w-md gap-3 text-sm">
            <div className="flex justify-between gap-4 border-b border-black/8 py-2">
              <dt className="text-[var(--muted)]">{copy.me.nickname}</dt>
              <dd>{displayName ?? copy.me.nicknameEmpty}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-black/8 py-2">
              <dt className="text-[var(--muted)]">{copy.me.userId}</dt>
              <dd className="font-mono text-xs">{me.user_id}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-black/8 py-2">
              <dt className="text-[var(--muted)]">{copy.me.role}</dt>
              <dd>{roleLabel(profile.role)}</dd>
            </div>
          </dl>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              className="rounded-full bg-[var(--accent)] px-5 py-3 text-white"
              href="/goals"
            >
              {copy.me.viewGoals}
            </Link>
            <Link
              className="rounded-full border border-black/15 px-5 py-3"
              href="/practices"
            >
              {copy.me.viewPractices}
            </Link>
            <button
              type="button"
              className="rounded-full border border-black/15 px-5 py-3 disabled:opacity-50"
              onClick={onLogout}
              disabled={actionBusy !== null}
            >
              {actionBusy === 'logout' ? copy.me.loggingOut : copy.me.logout}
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
            <h2 className="text-xl">{copy.me.profileSummary}</h2>
            {summary ? (
              <p className="mt-3 leading-relaxed text-[var(--muted)]">
                {summary}
              </p>
            ) : (
              <p className="mt-3 text-[var(--muted)]">{copy.me.profileEmpty}</p>
            )}
            <p className="mt-2 text-xs text-[var(--muted)]">
              {copy.me.profileVersion(profile.profile_version ?? 0)}
            </p>
            <button
              type="button"
              className="mt-6 rounded-full border border-black/15 px-4 py-2"
              onClick={() => setPanelOpen(true)}
            >
              {copy.me.openProfile}
            </button>
          </div>

          <div className="rounded-3xl bg-white p-7 shadow-sm">
            <h2 className="text-xl">{copy.me.pointsTitle}</h2>
            <dl className="mt-4 grid grid-cols-2 gap-4">
              <div>
                <dt className="text-sm text-[var(--muted)]">
                  {copy.me.pointsEarned}
                </dt>
                <dd className="mt-1 text-2xl">
                  {points.earned}
                  <span className="ml-1 text-sm text-[var(--muted)]">
                    {copy.me.pointsUnit}
                  </span>
                </dd>
              </div>
              <div>
                <dt className="text-sm text-[var(--muted)]">
                  {copy.me.pointsRemaining}
                </dt>
                <dd className="mt-1 text-2xl">
                  {points.remaining}
                  <span className="ml-1 text-sm text-[var(--muted)]">
                    {copy.me.pointsUnit}
                  </span>
                </dd>
              </div>
            </dl>
            <button
              type="button"
              className="mt-6 rounded-full border border-black/15 px-4 py-2"
              onClick={onRecharge}
            >
              {copy.me.recharge}
            </button>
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
