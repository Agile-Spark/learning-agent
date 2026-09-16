'use client';

import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import {
  profileSummaryText,
  ROLE_PRESETS,
  roleLabel,
} from '@/lib/profile-display';
import {
  useProfileChatMutation,
  useProfileQuery,
  useProfileRegenerateMutation,
  usePutProfileRoleMutation,
} from '@/lib/query/hooks';
import type { ProfileRolePreset } from '@/lib/schemas/profile';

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
  const titleId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const initialRole = roleFormFromProfile(profile?.role);
  const [preset, setPreset] = useState<ProfileRolePreset>(initialRole.preset);
  const [customLabel, setCustomLabel] = useState(initialRole.customLabel);
  const [message, setMessage] = useState('');
  const [chat, setChat] = useState<ChatLine[]>([]);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const profileQuery = useProfileQuery(true);
  const currentProfile = profileQuery.data;
  const hasRole = Boolean(currentProfile?.role);
  const putRole = usePutProfileRoleMutation();
  const chatTurn = useProfileChatMutation();
  const regenerateProfile = useProfileRegenerateMutation();

  const busy = putRole.isPending
    ? 'role'
    : chatTurn.isPending
      ? 'chat'
      : regenerateProfile.isPending
        ? 'regen'
        : null;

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

  const showToast = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(null), 2800);
  }, []);

  const handleClose = () => {
    setError(null);
    onClose();
  };

  const saveRole = () => {
    setError(null);
    if (preset === 'custom' && customLabel.trim().length < 2) {
      setError(copy.profileSetup.customPlaceholder);
      return;
    }
    putRole.mutate(
      {
        preset,
        custom_label: preset === 'custom' ? customLabel.trim() : null,
      },
      {
        onSuccess: () => {
          showToast(copy.profileSetup.roleSaved);
        },
        onError: (err) => {
          setError(userMessageFromApiError(err));
        },
      }
    );
  };

  const sendChat = () => {
    setError(null);
    if (!hasRole) {
      setError(copy.profileSetup.chatDisabledNoRole);
      return;
    }
    const text = message.trim();
    if (!text) {
      return;
    }
    setMessage('');
    setChat((prev) => [...prev, { role: 'user', text }]);
    chatTurn.mutate(text, {
      onSuccess: (res) => {
        setChat((prev) => [
          ...prev,
          { role: 'assistant', text: res.assistant_message },
        ]);
      },
      onError: (err) => {
        setError(userMessageFromApiError(err));
      },
    });
  };

  const regenerate = () => {
    setError(null);
    if (!hasRole) {
      setError(copy.profileSetup.chatDisabledNoRole);
      return;
    }
    regenerateProfile.mutate(undefined, {
      onSuccess: () => {
        showToast(copy.profileSetup.regenerated);
      },
      onError: (err) => {
        setError(userMessageFromApiError(err));
      },
    });
  };

  const summary = currentProfile ? profileSummaryText(currentProfile) : null;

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
          {copy.profileSetup.title}
        </h2>
        <button
          type="button"
          className="rounded-full border border-black/15 px-3 py-1 text-sm"
          onClick={handleClose}
        >
          {copy.profileSetup.close}
        </button>
      </div>

      <div className="grid gap-8 px-6 py-6">
        <section aria-labelledby="profile-step-role">
          <h3
            id="profile-step-role"
            className="text-sm tracking-wide text-[var(--muted)]"
          >
            {copy.profileSetup.stepRole}
          </h3>
          <p className="mt-2 text-sm text-[var(--muted)]">
            {copy.profileSetup.roleHint}
          </p>
          <fieldset className="mt-4 grid gap-2">
            <legend className="sr-only">{copy.profileSetup.stepRole}</legend>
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
                <span>{copy.roles[value]}</span>
              </label>
            ))}
          </fieldset>
          {preset === 'custom' ? (
            <label className="mt-4 block text-sm">
              <span className="text-[var(--muted)]">
                {copy.profileSetup.customLabel}
              </span>
              <input
                className="mt-2 w-full rounded-2xl border border-black/15 px-4 py-3"
                value={customLabel}
                onChange={(e) => setCustomLabel(e.target.value)}
                placeholder={copy.profileSetup.customPlaceholder}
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
            {busy === 'role'
              ? copy.profileSetup.savingRole
              : copy.profileSetup.saveRole}
          </button>
          {hasRole ? (
            <p className="mt-3 text-sm text-[var(--muted)]" role="status">
              {copy.me.role}：{roleLabel(currentProfile?.role)}
            </p>
          ) : null}
        </section>

        <section aria-labelledby="profile-step-chat">
          <h3
            id="profile-step-chat"
            className="text-sm tracking-wide text-[var(--muted)]"
          >
            {copy.profileSetup.stepChat}
          </h3>
          {!hasRole ? (
            <p
              className="mt-3 rounded-2xl bg-[var(--background)] px-4 py-3 text-sm"
              role="status"
            >
              {copy.profileSetup.chatDisabledNoRole}
            </p>
          ) : null}

          <div
            className="mt-4 max-h-56 space-y-3 overflow-y-auto rounded-2xl bg-[var(--background)] p-4"
            aria-live="polite"
          >
            {chat.length === 0 ? (
              <p className="text-sm text-[var(--muted)]">
                {copy.profileSetup.chatEmpty}
              </p>
            ) : (
              chat.map((line, i) => (
                <div key={`${line.role}-${i}`} className="text-sm">
                  <span className="font-semibold text-[var(--accent)]">
                    {line.role === 'user'
                      ? copy.profileSetup.you
                      : copy.profileSetup.assistant}
                  </span>
                  <p className="mt-1 whitespace-pre-wrap">{line.text}</p>
                </div>
              ))
            )}
          </div>

          <label className="mt-4 block">
            <span className="sr-only">{copy.profileSetup.chatPlaceholder}</span>
            <textarea
              className="min-h-24 w-full rounded-2xl border border-black/15 px-4 py-3 disabled:opacity-50"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder={copy.profileSetup.chatPlaceholder}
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
              {busy === 'chat'
                ? copy.profileSetup.sending
                : copy.profileSetup.send}
            </button>
            <button
              type="button"
              className="rounded-full border border-black/15 px-5 py-2.5 disabled:opacity-50"
              onClick={regenerate}
              disabled={!hasRole || busy !== null}
            >
              {busy === 'regen'
                ? copy.profileSetup.regenerating
                : copy.profileSetup.regenerate}
            </button>
          </div>
        </section>

        {summary ? (
          <section>
            <h3 className="text-sm tracking-wide text-[var(--muted)]">
              {copy.profileSetup.summaryTitle}
            </h3>
            <p className="mt-2 text-sm leading-relaxed">{summary}</p>
          </section>
        ) : null}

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
