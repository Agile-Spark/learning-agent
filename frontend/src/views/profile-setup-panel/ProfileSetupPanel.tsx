'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useLocale, useTranslations } from 'next-intl';
import { ChatConversation } from '@/components/chat-conversation';
import { ChatMessage } from '@/components/chat-message';
import { LinkButton } from '@/components/link-button';
import { StreamFailure } from '@/components/live-text';
import { Markdown, StreamMarkdown } from '@/components/markdown';
import { PromptInput } from '@/components/prompt-input';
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
import {
  Alert,
  Button,
  buttonVariants,
  Description,
  Input,
  Label,
  Modal,
  Radio,
  RadioGroup,
  TextField,
  Typography,
} from '@heroui/react';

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
  const [roleOpen, setRoleOpen] = useState(false);
  const [summaryOpen, setSummaryOpen] = useState(false);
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
    queueMicrotask(() => {
      setPreset(next.preset);
      setCustomLabel(next.customLabel);
    });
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
          setRoleOpen(false);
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
    <section className="flex flex-col gap-4" aria-label={t('stepRole')}>
      <Description>{t('roleHint')}</Description>
      <RadioGroup
        aria-label={t('stepRole')}
        name="profile-role"
        value={preset}
        onChange={(value) => setPreset(value as ProfileRolePreset)}
      >
        {ROLE_PRESETS.map((value) => (
          <Radio key={value} value={value}>
            <Radio.Content>
              <Radio.Control>
                <Radio.Indicator />
              </Radio.Control>
              {tRoles(value)}
            </Radio.Content>
          </Radio>
        ))}
      </RadioGroup>
      {preset === 'custom' ? (
        <TextField fullWidth value={customLabel} onChange={setCustomLabel}>
          <Label>{t('customLabel')}</Label>
          <Input maxLength={40} placeholder={t('customPlaceholder')} />
        </TextField>
      ) : null}
      <Button
        isDisabled={busy !== null}
        isPending={busy === 'role'}
        onPress={saveRole}
      >
        {busy === 'role' ? t('savingRole') : t('saveRole')}
      </Button>
      {hasRole ? (
        <Description role="status">
          {tMe('role')}：{roleLabel(currentProfile?.role)}
        </Description>
      ) : null}
    </section>
  );

  const confirmAction =
    ctaState === 'hidden' ? null : (
      <Button
        size="sm"
        aria-busy={ctaState === 'saving'}
        isDisabled={confirmDisabled}
        isPending={ctaState === 'saving'}
        onPress={confirmSave}
      >
        {confirmButtonLabel}
      </Button>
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
          <Alert className="mx-4 mt-3 shrink-0 sm:mx-6" role="status">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{t('chatDisabledNoRole')}</Alert.Description>
            </Alert.Content>
          </Alert>
        ) : null}
        <ChatConversation
          className="min-h-0 flex-1 px-4 sm:px-6"
          initial="instant"
          resize="instant"
          stickToBottomKey={chatStickToBottomKey}
        >
          <ChatConversation.Content
            className={`w-full py-4 ${chat.length === 0 ? 'flex min-h-full items-center justify-center' : ''}`}
          >
            {chat.length === 0 ? (
              <p className="py-8 text-sm text-muted">{t('chatEmpty')}</p>
            ) : (
              chat.map((line, i) =>
                line.role === 'user' ? (
                  <ChatMessage.User key={`${line.role}-${i}`}>
                    <ChatMessage.Bubble className="bg-accent text-white">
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
          <Alert
            className="mx-4 mb-3 shrink-0 sm:mx-6"
            role="alert"
            status="danger"
          >
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{error}</Alert.Description>
            </Alert.Content>
          </Alert>
        ) : null}
        {toast ? (
          <Alert
            className="mx-4 mb-3 shrink-0 sm:mx-6"
            role="status"
            status="success"
          >
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{toast}</Alert.Description>
            </Alert.Content>
          </Alert>
        ) : null}
      </section>
      <div>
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
          <PromptInput.Shell>
            <PromptInput.Content>
              <PromptInput.TextArea
                placeholder={t('chatPlaceholder')}
                maxLength={4000}
              />
            </PromptInput.Content>
            <PromptInput.Toolbar>
              <PromptInput.ToolbarStart>
                <Button
                  size="sm"
                  variant="secondary"
                  isDisabled={!hasRole || busy !== null}
                  isPending={busy === 'regen'}
                  onPress={regenerate}
                >
                  {busy === 'regen' ? t('regenerating') : t('regenerate')}
                </Button>
                {confirmAction}
              </PromptInput.ToolbarStart>
              <PromptInput.ToolbarEnd>
                <PromptInput.Send aria-label={t('send')} />
              </PromptInput.ToolbarEnd>
            </PromptInput.Toolbar>
          </PromptInput.Shell>
        </PromptInput>
        {ctaState === 'ready_with_error' && confirmError ? (
          <Alert className="mt-2" role="alert" status="danger">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{confirmError}</Alert.Description>
            </Alert.Content>
          </Alert>
        ) : null}
        {ctaState === 'disabled_no_structure' ? (
          <Description className="mt-2" role="status">
            {t('confirmDisabledHint')}
          </Description>
        ) : null}
      </div>
    </div>
  );

  return (
    <div className="flex min-h-0 w-full flex-1 flex-col gap-5 py-5 sm:gap-6 sm:py-7">
      <header className="flex shrink-0 flex-col gap-4 md:flex-row md:items-end md:justify-between md:gap-6">
        <div>
          <LinkButton href="/me" size="sm" variant="ghost">
            ← {tMe('title')}
          </LinkButton>
          <Typography className="mt-3" type="h1">
            {t('title')}
          </Typography>
          <Typography className="mt-2 max-w-2xl" color="muted" type="body-sm">
            {t('pageHint')}
          </Typography>
        </div>
        <nav
          className="flex shrink-0 flex-wrap items-center gap-2"
          aria-label={t('pageMenu')}
        >
          <a href="#profile-chat" className={buttonVariants({ size: 'sm' })}>
            {t('stepChat')}
          </a>
          <Button
            size="sm"
            variant="outline"
            onPress={() => setSummaryOpen(true)}
          >
            {t('summaryTitle')}
          </Button>
          <Button size="sm" variant="outline" onPress={() => setRoleOpen(true)}>
            {t('roleMenu')} · {roleLabel(currentProfile?.role)}
          </Button>
        </nav>
      </header>

      <Modal.Backdrop isOpen={roleOpen} onOpenChange={setRoleOpen}>
        <Modal.Container scroll="inside" size="md">
          <Modal.Dialog>
            <Modal.CloseTrigger aria-label={t('close')} />
            <Modal.Header>
              <Modal.Heading>{t('stepRole')}</Modal.Heading>
            </Modal.Header>
            <Modal.Body>{roleSection}</Modal.Body>
          </Modal.Dialog>
        </Modal.Container>
      </Modal.Backdrop>

      <Modal.Backdrop isOpen={summaryOpen} onOpenChange={setSummaryOpen}>
        <Modal.Container scroll="inside" size="lg">
          <Modal.Dialog>
            <Modal.CloseTrigger aria-label={t('close')} />
            <Modal.Header>
              <Modal.Heading>{t('summaryTitle')}</Modal.Heading>
            </Modal.Header>
            <Modal.Body>
              <div id="profile-summary">
                {summary ? (
                  <Typography type="body">{summary}</Typography>
                ) : (
                  <Typography color="muted" type="body-sm">
                    {t('summaryEmpty')}
                  </Typography>
                )}
              </div>
            </Modal.Body>
          </Modal.Dialog>
        </Modal.Container>
      </Modal.Backdrop>

      {body}
    </div>
  );
}
