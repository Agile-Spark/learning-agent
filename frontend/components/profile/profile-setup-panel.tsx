'use client';

import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useLocale, useTranslations } from 'next-intl';
import { StreamFailure } from '@/components/stream/live-text';
import { Link } from '@/i18n/navigation';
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
import { ChatConversation } from '@/ui/chat-conversation';
import { ChatMessage } from '@/ui/chat-message';
import { Markdown, StreamMarkdown } from '@/ui/markdown';
import { PromptInput } from '@/ui/prompt-input';

type ChatLine = {
  role: 'user' | 'assistant';
  text: string;
};

const PROFILE_STREAM_ANIMATION = {
  animation: 'fadeIn',
  sep: 'char',
  stagger: 14,
} as const;

type Props = {
  profile: { role?: string | null } | null;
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

export function ProfileSetupPanel({ profile }: Props) {
  const t = useTranslations('profileSetup');
  const tMe = useTranslations('me');
  const tRoles = useTranslations('roles');
  const locale = useLocale() as AppLocale;
  const apiErrorMessage = useApiErrorMessage();
  const roleLabel = useRoleLabel();
  const profileSummaryText = useProfileSummaryText();
  const titleId = useId();
  const roleDialogRef = useRef<HTMLDialogElement>(null);
  const summaryDialogRef = useRef<HTMLDialogElement>(null);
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
    if (!currentProfile?.role) {
      return;
    }
    const next = roleFormFromProfile(currentProfile.role);
    setPreset(next.preset);
    setCustomLabel(next.customLabel);
  }, [currentProfile?.role]);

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

  const openRoleDialog = () => {
    roleDialogRef.current?.showModal();
  };

  const closeRoleDialog = () => {
    roleDialogRef.current?.close();
  };

  const openSummaryDialog = () => {
    summaryDialogRef.current?.showModal();
  };

  const closeSummaryDialog = () => {
    summaryDialogRef.current?.close();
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
          closeRoleDialog();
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
        onError: (err) => {
          setDraftAssistant(null);
          setError(apiErrorMessage(err));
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
    setError(null);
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
        onError: (err) => {
          setDraftAssistant(null);
          setError(apiErrorMessage(err));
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
        onError: (err) => {
          setSummaryDraft(null);
          setError(apiErrorMessage(err));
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

  const chatStatus = chatTurn.isPending
    ? 'streaming'
    : chatFailed
      ? 'error'
      : 'ready';

  const chatStickToBottomKey = `${chat.length}:${draftAssistant?.length ?? 0}:${summaryDraft?.length ?? 0}`;

  const roleSection = (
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
  );

  const confirmAction =
    ctaState === 'hidden' ? null : (
      <button
        type="button"
        className={`rounded-full bg-[var(--accent)] px-5 py-2.5 text-white ${
          confirmDisabled ? 'opacity-50' : ''
        }`}
        onClick={confirmSave}
        disabled={confirmDisabled}
        aria-busy={ctaState === 'saving'}
      >
        {confirmButtonLabel}
      </button>
    );

  const body = (
    <div className="flex min-h-0 flex-1 flex-col">
      <section
        id="profile-chat"
        className="flex min-h-0 flex-1 flex-col"
        aria-labelledby="profile-step-chat"
      >
        <h3 id="profile-step-chat" className="sr-only">
          {t('stepChat')}
        </h3>
        {!hasRole ? (
          <p
            className="mx-4 mt-3 shrink-0 rounded-2xl bg-[var(--background)] px-4 py-3 text-sm sm:mx-6"
            role="status"
          >
            {t('chatDisabledNoRole')}
          </p>
        ) : null}
        <ChatConversation
          className="min-h-0 flex-1 px-4 sm:px-6"
          initial="instant"
          resize="instant"
          stickToBottomKey={chatStickToBottomKey}
        >
          <ChatConversation.Content
            className={`mx-auto w-full max-w-3xl py-4 ${chat.length === 0 ? 'flex min-h-full items-center justify-center' : ''}`}
          >
            {chat.length === 0 ? (
              <p className="py-8 text-sm text-[var(--muted)]">
                {t('chatEmpty')}
              </p>
            ) : (
              chat.map((line, i) =>
                line.role === 'user' ? (
                  <ChatMessage.User key={`${line.role}-${i}`}>
                    <ChatMessage.Bubble className="bg-[var(--accent)] text-white">
                      <ChatMessage.Content className="whitespace-pre-wrap text-white">
                        {line.text}
                      </ChatMessage.Content>
                    </ChatMessage.Bubble>
                  </ChatMessage.User>
                ) : (
                  <ChatMessage.Assistant key={`${line.role}-${i}`}>
                    <ChatMessage.Avatar
                      alt={t('assistant')}
                      fallback={t('assistant').slice(0, 1)}
                    />
                    <ChatMessage.Body>
                      <ChatMessage.Content>
                        <Markdown>{line.text}</Markdown>
                      </ChatMessage.Content>
                    </ChatMessage.Body>
                  </ChatMessage.Assistant>
                )
              )
            )}
            {draftAssistant !== null ? (
              <ChatMessage.Assistant>
                <ChatMessage.Avatar
                  alt={t('assistant')}
                  fallback={t('assistant').slice(0, 1)}
                />
                <ChatMessage.Body>
                  <ChatMessage.Content>
                    <StreamMarkdown
                      isStreaming
                      animated={PROFILE_STREAM_ANIMATION}
                      caret="block"
                    >
                      {draftAssistant}
                    </StreamMarkdown>
                  </ChatMessage.Content>
                </ChatMessage.Body>
              </ChatMessage.Assistant>
            ) : null}
            {summaryDraft !== null ? (
              <ChatMessage.Assistant>
                <ChatMessage.Avatar
                  alt={t('assistant')}
                  fallback={t('assistant').slice(0, 1)}
                />
                <ChatMessage.Body>
                  <ChatMessage.Content>
                    <StreamMarkdown
                      isStreaming
                      animated={PROFILE_STREAM_ANIMATION}
                      caret="block"
                    >
                      {summaryDraft}
                    </StreamMarkdown>
                  </ChatMessage.Content>
                </ChatMessage.Body>
              </ChatMessage.Assistant>
            ) : null}
            {chatFailed ? <StreamFailure onRetry={retryChat} /> : null}
            {summaryFailed ? <StreamFailure onRetry={regenerate} /> : null}
            <ChatConversation.ScrollAnchor />
          </ChatConversation.Content>
          <ChatConversation.ScrollButton aria-label={t('scrollToBottom')} />
        </ChatConversation>
        {error ? (
          <p
            className="mx-4 mb-3 rounded-2xl bg-red-50 px-4 py-3 text-sm text-red-800 sm:mx-6"
            role="alert"
          >
            {error}
          </p>
        ) : null}
        {toast ? (
          <p
            className="mx-4 mb-3 rounded-2xl bg-[var(--accent)]/10 px-4 py-3 text-sm sm:mx-6"
            role="status"
          >
            {toast}
          </p>
        ) : null}
      </section>
      <div className="shrink-0 border-t border-black/8 bg-[#f8f9fa] px-4 py-4 sm:px-7 sm:py-5">
        <PromptInput
          value={message}
          onValueChange={setMessage}
          onSubmit={sendChat}
          status={chatStatus}
          isDisabled={
            !hasRole ||
            busy === 'role' ||
            busy === 'regen' ||
            busy === 'confirm'
          }
          lockInputOnRun
        >
          <PromptInput.Shell className="!rounded-xl !border !border-[#d4d4d4] !bg-white">
            <PromptInput.Content>
              <PromptInput.TextArea
                placeholder={t('chatPlaceholder')}
                maxLength={4000}
              />
            </PromptInput.Content>
            <PromptInput.Toolbar>
              <PromptInput.ToolbarStart>
                <button
                  type="button"
                  className="rounded-full border border-black/15 px-4 py-2 text-sm disabled:opacity-50"
                  onClick={regenerate}
                  disabled={!hasRole || busy !== null}
                >
                  {busy === 'regen' ? t('regenerating') : t('regenerate')}
                </button>
                {confirmAction}
              </PromptInput.ToolbarStart>
              <PromptInput.ToolbarEnd>
                <PromptInput.Send aria-label={t('send')} />
              </PromptInput.ToolbarEnd>
            </PromptInput.Toolbar>
          </PromptInput.Shell>
        </PromptInput>
        {ctaState === 'ready_with_error' && confirmError ? (
          <p className="mt-2 text-sm text-red-800" role="alert">
            {confirmError}
          </p>
        ) : null}
        {ctaState === 'disabled_no_structure' ? (
          <p className="mt-2 text-sm text-[var(--muted)]" role="status">
            {t('confirmDisabledHint')}
          </p>
        ) : null}
      </div>
    </div>
  );

  return (
    <div className="mx-auto flex min-h-0 w-full max-w-5xl flex-1 flex-col gap-5 py-5 sm:gap-6 sm:py-7">
      <header className="flex shrink-0 flex-col gap-4 md:flex-row md:items-end md:justify-between md:gap-6">
        <div>
          <Link
            href="/me"
            className="text-sm text-[var(--muted)] transition hover:text-[var(--ink)]"
          >
            ← {tMe('title')}
          </Link>
          <h1 className="mt-3">{t('title')}</h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-[var(--muted)]">
            {t('pageHint')}
          </p>
        </div>
        <nav
          className="flex shrink-0 flex-wrap items-center gap-2"
          aria-label={t('pageMenu')}
        >
          <a
            href="#profile-chat"
            className="rounded-full bg-[var(--ink)] px-4 py-2 text-sm text-white"
          >
            {t('stepChat')}
          </a>
          <button
            type="button"
            className="rounded-full border border-black/12 px-4 py-2 text-sm transition hover:border-[var(--accent)]"
            onClick={openSummaryDialog}
          >
            {t('summaryTitle')}
          </button>
          <button
            type="button"
            className="rounded-full border border-black/12 px-4 py-2 text-sm transition hover:border-[var(--accent)]"
            onClick={openRoleDialog}
          >
            {t('roleMenu')} · {roleLabel(currentProfile?.role)}
          </button>
        </nav>
      </header>

      <dialog
        ref={roleDialogRef}
        className="fixed inset-0 m-auto max-h-[90vh] w-[min(100%,32rem)] overflow-y-auto rounded-3xl border-0 bg-white p-0 shadow-xl backdrop:bg-black/40"
        aria-labelledby={`${titleId}-role`}
        onCancel={(e) => {
          e.preventDefault();
          closeRoleDialog();
        }}
      >
        <div className="flex items-center justify-between gap-4 border-b border-black/8 px-6 py-5">
          <h2 id={`${titleId}-role`} className="text-xl">
            {t('stepRole')}
          </h2>
          <button
            type="button"
            className="rounded-full border border-black/15 px-3 py-1 text-sm"
            onClick={closeRoleDialog}
          >
            {t('close')}
          </button>
        </div>
        <div className="px-6 py-6">{roleSection}</div>
      </dialog>

      <dialog
        ref={summaryDialogRef}
        className="fixed inset-0 m-auto max-h-[80vh] w-[min(100%,42rem)] overflow-y-auto rounded-3xl border-0 bg-white p-0 shadow-xl backdrop:bg-black/40"
        aria-labelledby={`${titleId}-summary`}
        onCancel={(e) => {
          e.preventDefault();
          closeSummaryDialog();
        }}
      >
        <div className="flex items-center justify-between gap-4 border-b border-black/8 px-6 py-5">
          <h2 id={`${titleId}-summary`} className="text-xl">
            {t('summaryTitle')}
          </h2>
          <button
            type="button"
            className="rounded-full border border-black/15 px-3 py-1 text-sm"
            onClick={closeSummaryDialog}
          >
            {t('close')}
          </button>
        </div>
        <div id="profile-summary" className="px-6 py-6">
          {summary ? (
            <p className="leading-relaxed">{summary}</p>
          ) : (
            <p className="text-sm text-[var(--muted)]">{t('summaryEmpty')}</p>
          )}
        </div>
      </dialog>

      <section className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-[20px] border border-[#e8e8e8] bg-white">
        {body}
      </section>
    </div>
  );
}
