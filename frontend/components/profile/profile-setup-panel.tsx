'use client';

import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useLocale, useTranslations } from 'next-intl';
import { LiveText, StreamFailure } from '@/components/stream/live-text';
import type { AppLocale } from '@/i18n/routing';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import { ROLE_PRESETS } from '@/lib/profile-display';
import {
  useProfileSummaryText,
  useRoleLabel,
} from '@/lib/profile-display-hooks';
import {
  useProfileChatMutation,
  useProfileConfirmMutation,
  useProfileQuery,
  useProfileRegenerateMutation,
  usePutProfileRoleMutation,
} from '@/lib/query/hooks';
import type { ProfileRolePreset } from '@/lib/schemas/profile';
import { resolveProfileConfirmCtaState } from '@/lib/schemas/profile';

type ChatLine = {
  role: 'user' | 'assistant';
  text: string;
};

type Props = {
  open: boolean;
  profile: { role?: string | null } | null;
  onClose: () => void;
};

function roleFormFromProfile(role: string | null | undefined): {
  preset: ProfileRolePreset;
  customLabel: string;
} {
  if (!role) {
    return { preset: 'ai_developer', customLabel: '' };
  }
  const matched = ROLE_PRESETS.find((p) => p === role);
  if (matched) {
    return { preset: matched, customLabel: '' };
  }
  return { preset: 'custom', customLabel: role };
}

export function ProfileSetupPanel({ open, profile, onClose }: Props) {
  const t = useTranslations('profileSetup');
  const tMe = useTranslations('me');
  const tRoles = useTranslations('roles');
  const locale = useLocale() as AppLocale;
  const apiErrorMessage = useApiErrorMessage();
  const roleLabel = useRoleLabel();
  const profileSummaryText = useProfileSummaryText();
  const titleId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const initialRole = roleFormFromProfile(profile?.role);
  const [preset, setPreset] = useState<ProfileRolePreset>(initialRole.preset);
  const [customLabel, setCustomLabel] = useState(initialRole.customLabel);
  const [message, setMessage] = useState('');
  const [chat, setChat] = useState<ChatLine[]>([]);
  const [draftAssistant, setDraftAssistant] = useState<string | null>(null);
  const [chatFailed, setChatFailed] = useState(false);
  const [summaryDraft, setSummaryDraft] = useState<string | null>(null);
  const [summaryFailed, setSummaryFailed] = useState(false);
  const lastChatRef = useRef('');
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [confirmedHold, setConfirmedHold] = useState(false);
  const confirmHoldTimerRef = useRef<ReturnType<typeof setTimeout> | null>(
    null
  );

  const profileQuery = useProfileQuery(true);
  const currentProfile = profileQuery.data;
  const hasRole = Boolean(currentProfile?.role);
  const putRole = usePutProfileRoleMutation();
  const chatTurn = useProfileChatMutation();
  const regenerateProfile = useProfileRegenerateMutation();
  const confirmProfile = useProfileConfirmMutation();

  const busy = putRole.isPending
    ? 'role'
    : chatTurn.isPending
      ? 'chat'
      : regenerateProfile.isPending
        ? 'regen'
        : confirmProfile.isPending
          ? 'confirm'
          : null;

  const ctaState = resolveProfileConfirmCtaState({
    profile: currentProfile,
    busy: busy !== null && busy !== 'confirm',
    saving: confirmProfile.isPending,
    confirmedHold,
    error: confirmError,
  });

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) {
      return;
    }
    if (open && !el.open) {
      el.showModal();
    } else if (!open && el.open) {
      el.close();
    }
  }, [open]);

  useEffect(() => {
    return () => {
      if (confirmHoldTimerRef.current) {
        clearTimeout(confirmHoldTimerRef.current);
      }
    };
  }, []);

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const handleClose = () => {
    setError(null);
    setConfirmError(null);
    onClose();
  };

  const saveRole = () => {
    setError(null);
    if (preset === 'custom' && customLabel.trim().length < 2) {
      setError(t('customPlaceholder'));
      return;
    }
    putRole.mutate(
      {
        preset,
        custom_label: preset === 'custom' ? customLabel.trim() : null,
      },
      {
        onSuccess: () => {
          showToast(t('roleSaved'));
        },
        onError: (err) => {
          setError(apiErrorMessage(err));
        },
      }
    );
  };

  const sendChat = () => {
    setError(null);
    setConfirmError(null);
    if (!hasRole) {
      setError(t('chatDisabledNoRole'));
      return;
    }
    const text = message.trim();
    if (!text || draftAssistant !== null) {
      return;
    }
    setMessage('');
    setChatFailed(false);
    setSummaryFailed(false);
    lastChatRef.current = text;
    setChat((prev) => [...prev, { role: 'user', text }]);
    setDraftAssistant('');
    chatTurn.mutate(
      {
        message: text,
        onVisible: (fields) => {
          setDraftAssistant(fields.assistant_message || fields.text);
        },
      },
      {
        onSuccess: (res) => {
          setDraftAssistant(null);
          setChat((prev) => [
            ...prev,
            { role: 'assistant', text: res.assistant_message },
          ]);
        },
        onError: () => {
          setDraftAssistant(null);
          setChatFailed(true);
        },
      }
    );
  };

  const retryChat = () => {
    const text = lastChatRef.current;
    if (!text) {
      return;
    }
    setChatFailed(false);
    setDraftAssistant('');
    chatTurn.mutate(
      {
        message: text,
        onVisible: (fields) => {
          setDraftAssistant(fields.assistant_message || fields.text);
        },
      },
      {
        onSuccess: (res) => {
          setDraftAssistant(null);
          setChat((prev) => [
            ...prev,
            { role: 'assistant', text: res.assistant_message },
          ]);
        },
        onError: () => {
          setDraftAssistant(null);
          setChatFailed(true);
        },
      }
    );
  };

  const regenerate = () => {
    setError(null);
    if (!hasRole) {
      setError(t('chatDisabledNoRole'));
      return;
    }
    setSummaryFailed(false);
    setSummaryDraft('');
    regenerateProfile.mutate(
      {
        locale: locale === 'en' ? 'en' : 'zh',
        onVisible: (fields) => {
          setSummaryDraft(fields.summary || fields.text);
        },
      },
      {
        onSuccess: () => {
          setSummaryDraft(null);
          showToast(t('regenerated'));
        },
        onError: () => {
          setSummaryDraft(null);
          setSummaryFailed(true);
        },
      }
    );
  };

  const confirmSave = () => {
    if (ctaState !== 'ready' && ctaState !== 'ready_with_error') {
      return;
    }
    setConfirmError(null);
    confirmProfile.mutate(
      {
        expected_profile_version: currentProfile?.profile_version ?? null,
      },
      {
        onSuccess: () => {
          showToast(t('confirmSuccess'));
          setConfirmedHold(true);
          if (confirmHoldTimerRef.current) {
            clearTimeout(confirmHoldTimerRef.current);
          }
          confirmHoldTimerRef.current = setTimeout(() => {
            setConfirmedHold(false);
          }, 1800);
        },
        onError: (err) => {
          setConfirmError(apiErrorMessage(err) || t('confirmError'));
        },
      }
    );
  };

  const summary = currentProfile ? profileSummaryText(currentProfile) : null;

  const confirmButtonLabel =
    ctaState === 'saving'
      ? t('confirmSaving')
      : ctaState === 'confirmed'
        ? t('confirmSaved')
        : t('confirmSave');

  const confirmDisabled =
    ctaState === 'disabled_no_structure' ||
    ctaState === 'saving' ||
    ctaState === 'confirmed' ||
    busy === 'role' ||
    busy === 'chat' ||
    busy === 'regen';

  return (
    <dialog
      ref={dialogRef}
      className="fixed inset-0 m-auto max-h-[90vh] w-[min(100%,32rem)] overflow-y-auto rounded-3xl border-0 bg-white p-0 shadow-xl backdrop:bg-black/40"
      aria-labelledby={titleId}
      onClose={handleClose}
      onCancel={(e) => {
        e.preventDefault();
        handleClose();
      }}
    >
      <div className="flex items-start justify-between gap-4 border-b border-black/8 px-6 py-5">
        <h2 id={titleId} className="text-xl">
          {t('title')}
        </h2>
        <button
          type="button"
          className="rounded-full border border-black/15 px-3 py-1 text-sm"
          onClick={handleClose}
        >
          {t('close')}
        </button>
      </div>

      <div className="grid gap-8 px-6 py-6">
        <section aria-labelledby="profile-step-role">
          <h3
            id="profile-step-role"
            className="text-sm tracking-wide text-[var(--muted)]"
          >
            {t('stepRole')}
          </h3>
          <p className="mt-2 text-sm text-[var(--muted)]">{t('roleHint')}</p>
          <fieldset className="mt-4 grid gap-2">
            <legend className="sr-only">{t('stepRole')}</legend>
            {ROLE_PRESETS.map((value) => (
              <label
                key={value}
                className="flex cursor-pointer items-center gap-3 rounded-2xl border border-black/10 px-4 py-3 has-[:checked]:border-[var(--accent)] has-[:checked]:bg-[var(--accent)]/5"
              >
                <input
                  type="radio"
                  name="profile-role"
                  value={value}
                  checked={preset === value}
                  onChange={() => setPreset(value)}
                  className="accent-[var(--accent)]"
                />
                <span>{tRoles(value)}</span>
              </label>
            ))}
          </fieldset>
          {preset === 'custom' ? (
            <label className="mt-4 block text-sm">
              <span className="text-[var(--muted)]">{t('customLabel')}</span>
              <input
                className="mt-2 w-full rounded-2xl border border-black/15 px-4 py-3"
                value={customLabel}
                onChange={(e) => setCustomLabel(e.target.value)}
                placeholder={t('customPlaceholder')}
                maxLength={40}
              />
            </label>
          ) : null}
          <button
            type="button"
            className="mt-4 rounded-full bg-[var(--accent)] px-5 py-2.5 text-white disabled:opacity-50"
            onClick={saveRole}
            disabled={busy !== null}
          >
            {busy === 'role' ? t('savingRole') : t('saveRole')}
          </button>
          {hasRole ? (
            <p className="mt-3 text-sm text-[var(--muted)]" role="status">
              {tMe('role')}：{roleLabel(currentProfile?.role)}
            </p>
          ) : null}
        </section>

        {summaryDraft !== null ? (
          <section aria-busy="true">
            <h3 className="text-sm text-[var(--slate)]">{t('summaryTitle')}</h3>
            <div className="mt-2">
              <LiveText text={summaryDraft} active />
            </div>
          </section>
        ) : summary ? (
          <section>
            <div className="flex flex-wrap items-baseline gap-2">
              <h3 className="text-sm tracking-wide text-[var(--muted)]">
                {t('summaryTitle')}
              </h3>
              {ctaState === 'confirmed' ? (
                <span className="text-xs text-[var(--muted)]">
                  {t('confirmedBadge')}
                </span>
              ) : null}
            </div>
            <p className="mt-2 text-sm leading-relaxed">{summary}</p>

            {ctaState !== 'hidden' ? (
              <div className="mt-4">
                {ctaState === 'ready_with_error' && confirmError ? (
                  <p
                    className="mb-3 rounded-2xl bg-red-50 px-4 py-3 text-sm text-red-800"
                    role="alert"
                  >
                    {confirmError}
                  </p>
                ) : null}
                <button
                  type="button"
                  className={`min-h-11 w-full rounded-full bg-[var(--accent)] px-5 py-2.5 text-white ${
                    confirmDisabled ? 'opacity-50' : ''
                  }`}
                  onClick={confirmSave}
                  disabled={confirmDisabled}
                  aria-busy={ctaState === 'saving'}
                >
                  {confirmButtonLabel}
                </button>
                {ctaState === 'disabled_no_structure' ? (
                  <p className="mt-2 text-sm text-[var(--muted)]" role="status">
                    {t('confirmDisabledHint')}
                  </p>
                ) : null}
              </div>
            ) : null}
          </section>
        ) : (
          <section role="status">
            <h3 className="text-sm tracking-wide text-[var(--muted)]">
              {t('summaryTitle')}
            </h3>
            <p className="mt-2 text-sm text-[var(--muted)]">
              {t('summaryEmpty')}
            </p>
          </section>
        )}

        {summaryFailed ? <StreamFailure onRetry={regenerate} /> : null}

        <section aria-labelledby="profile-step-chat">
          <h3
            id="profile-step-chat"
            className="text-sm tracking-wide text-[var(--muted)]"
          >
            {t('stepChat')}
          </h3>
          {!hasRole ? (
            <p
              className="mt-3 rounded-2xl bg-[var(--background)] px-4 py-3 text-sm"
              role="status"
            >
              {t('chatDisabledNoRole')}
            </p>
          ) : null}

          <div
            className="mt-4 max-h-56 space-y-3 overflow-y-auto rounded-2xl bg-[var(--background)] p-4"
            aria-live="polite"
          >
            {chat.length === 0 ? (
              <p className="text-sm text-[var(--muted)]">{t('chatEmpty')}</p>
            ) : (
              chat.map((line, i) => (
                <div key={`${line.role}-${i}`} className="text-sm">
                  <span className="font-semibold text-[var(--accent)]">
                    {line.role === 'user' ? t('you') : t('assistant')}
                  </span>
                  <p className="mt-1 whitespace-pre-wrap">{line.text}</p>
                </div>
              ))
            )}
            {draftAssistant !== null ? (
              <LiveText text={draftAssistant} active />
            ) : null}
            {chatFailed ? <StreamFailure onRetry={retryChat} /> : null}
          </div>

          <label className="mt-4 block">
            <span className="sr-only">{t('chatPlaceholder')}</span>
            <textarea
              className="min-h-24 w-full rounded-2xl border border-black/15 px-4 py-3 disabled:opacity-50"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder={t('chatPlaceholder')}
              disabled={!hasRole || busy !== null}
              maxLength={4000}
            />
          </label>
          <div className="mt-3 flex flex-wrap gap-3">
            <button
              type="button"
              className="rounded-full bg-[var(--accent)] px-5 py-2.5 text-white disabled:opacity-50"
              onClick={sendChat}
              disabled={!hasRole || busy !== null || !message.trim()}
            >
              {busy === 'chat' ? t('sending') : t('send')}
            </button>
            <button
              type="button"
              className="rounded-full border border-black/15 px-5 py-2.5 disabled:opacity-50"
              onClick={regenerate}
              disabled={!hasRole || busy !== null}
            >
              {busy === 'regen' ? t('regenerating') : t('regenerate')}
            </button>
          </div>
        </section>

        {error ? (
          <p
            className="rounded-2xl bg-red-50 px-4 py-3 text-sm text-red-800"
            role="alert"
          >
            {error}
          </p>
        ) : null}
        {toast ? (
          <p
            className="rounded-2xl bg-[var(--accent)]/10 px-4 py-3 text-sm"
            role="status"
          >
            {toast}
          </p>
        ) : null}
      </div>
    </dialog>
  );
}
