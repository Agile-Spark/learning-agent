'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useLocale, useTranslations } from 'next-intl';
import { LinkButton } from '@/components';
import { ChatMessage } from '@/components/chat-message';
import { StreamFailure } from '@/components/live-text';
import { StreamMarkdown } from '@/components/markdown';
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
  LearningChat,
  type LearningChatLabels,
  type LearningChatMessage,
  type LearningChatMessagePlugin,
} from '@/views/learning-chat';
import {
  Button,
  Description,
  Input,
  Label,
  Modal,
  Radio,
  RadioGroup,
  TextField,
  toast,
  Typography,
} from '@heroui/react';

type ChatLine = {
  role: 'user' | 'assistant';
  text: string;
};

interface ProfileChatMessage extends LearningChatMessage {
  kind?: 'chat-retry' | 'summary-retry';
}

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

  const showError = useCallback((text: string) => {
    toast.danger(text);
  }, []);

  const showSuccess = useCallback((text: string) => {
    toast.success(text);
  }, []);

  const saveRole = () => {
    if (preset === 'custom' && customLabel.trim().length < 2) {
      showError(t('customPlaceholder'));
      return;
    }
    putRole.mutate(
      {
        preset,
        custom_label: preset === 'custom' ? customLabel.trim() : null,
      },
      {
        onSuccess: () => {
          showSuccess(t('roleSaved'));
          setRoleOpen(false);
        },
        onError: (err) => {
          showError(apiErrorMessage(err));
        },
      }
    );
  };

  const sendChat = (text: string) => {
    setConfirmError(null);
    if (!hasRole) {
      showError(t('chatDisabledNoRole'));
      return;
    }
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
          showError(apiErrorMessage(err));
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
        onError: (err) => {
          setDraftAssistant(null);
          showError(apiErrorMessage(err));
          setChatFailed(true);
        },
      }
    );
  };

  const regenerate = () => {
    if (!hasRole) {
      showError(t('chatDisabledNoRole'));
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
          showSuccess(t('regenerated'));
        },
        onError: (err) => {
          setSummaryDraft(null);
          showError(apiErrorMessage(err));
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
          showSuccess(t('confirmSuccess'));
          setConfirmedHold(true);
          if (confirmHoldTimerRef.current) {
            clearTimeout(confirmHoldTimerRef.current);
          }
          confirmHoldTimerRef.current = setTimeout(() => {
            setConfirmedHold(false);
          }, 1800);
        },
        onError: (err) => {
          const message = apiErrorMessage(err) || t('confirmError');
          setConfirmError(message);
          showError(message);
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

  const chatStatus = chatTurn.isPending ? 'streaming' : 'ready';

  const chatStickToBottomKey = `${chat.length}:${draftAssistant?.length ?? 0}:${summaryDraft?.length ?? 0}`;

  const chatLabels: LearningChatLabels = {
    approve: t('chatLabels.approve'),
    approvalNeeded: t('chatLabels.approvalNeeded'),
    assistantAvatar: t('assistant'),
    assistantAvatarFallback: t('assistant').slice(0, 1),
    attach: t('chatLabels.attach'),
    copy: t('chatLabels.copy'),
    loading: t('chatLabels.loading'),
    menu: t('chatLabels.menu'),
    model: t('chatLabels.model'),
    placeholder: t('chatPlaceholder'),
    regenerate: t('regenerate'),
    reject: t('chatLabels.reject'),
    removeAttachment: t('chatLabels.removeAttachment'),
    scrollToBottom: t('scrollToBottom'),
    selectModel: t('chatLabels.selectModel'),
    send: t('send'),
    stop: t('chatLabels.stop'),
    thumbsDown: t('chatLabels.thumbsDown'),
    thumbsUp: t('chatLabels.thumbsUp'),
    toolUsed: t('chatLabels.toolUsed'),
  };

  const chatMessages: ProfileChatMessage[] = chat.map((line, index) => ({
    id: `profile-${index}`,
    role: line.role,
    ...(line.role === 'user' ? { text: line.text } : { markdown: line.text }),
  }));

  if (draftAssistant !== null) {
    chatMessages.push({
      id: 'profile-draft',
      role: 'assistant',
      markdown: draftAssistant,
      status: 'streaming',
    });
  }
  if (summaryDraft !== null) {
    chatMessages.push({
      id: 'summary-draft',
      role: 'assistant',
      markdown: summaryDraft,
      status: 'streaming',
    });
  }
  if (chatFailed) {
    chatMessages.push({
      id: 'chat-retry',
      kind: 'chat-retry',
      role: 'assistant',
    });
  }
  if (summaryFailed) {
    chatMessages.push({
      id: 'summary-retry',
      kind: 'summary-retry',
      role: 'assistant',
    });
  }

  const chatPlugins: LearningChatMessagePlugin<ProfileChatMessage>[] = [
    {
      id: 'assistant-streaming',
      role: 'assistant',
      matches: (item) => item.status === 'streaming',
      render: (item) => (
        <ChatMessage.Content>
          <StreamMarkdown
            isStreaming
            animated={PROFILE_STREAM_ANIMATION}
            caret="block"
          >
            {item.markdown ?? ''}
          </StreamMarkdown>
        </ChatMessage.Content>
      ),
    },
    {
      id: 'profile-retry',
      role: 'assistant',
      matches: (item) =>
        item.kind === 'chat-retry' || item.kind === 'summary-retry',
      render: (item) => (
        <StreamFailure
          onRetry={item.kind === 'chat-retry' ? retryChat : regenerate}
        />
      ),
    },
  ];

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

  const header = (
    <header className="flex shrink-0 flex-col gap-4 md:flex-row md:items-end md:justify-between md:gap-6">
      <div>
        <LinkButton href="/me" size="sm" variant="ghost">
          {tMe('title')}
        </LinkButton>
        <Typography className="mt-2 max-w-2xl" color="muted" type="body-sm">
          {t('pageHint')}
        </Typography>
      </div>
      <nav
        className="flex shrink-0 flex-wrap items-center gap-2"
        aria-label={t('pageMenu')}
      >
        <Button size="sm" variant="ghost" onPress={() => setSummaryOpen(true)}>
          {t('summaryTitle')}
        </Button>
        <Button size="sm" variant="ghost" onPress={() => setRoleOpen(true)}>
          {t('roleMenu')} · {roleLabel(currentProfile?.role)}
        </Button>
      </nav>
    </header>
  );

  const body = (
    <div className="flex min-h-0 flex-1 flex-col">
      <section
        id="profile-chat"
        className="flex min-h-0 flex-1 flex-col"
        aria-labelledby="profile-step-chat"
      >
        <LearningChat
          className="flex-1"
          emptyState={
            <p className="py-8 text-sm text-muted">{t('chatEmpty')}</p>
          }
          isDisabled={
            !hasRole ||
            busy === 'role' ||
            busy === 'regen' ||
            busy === 'confirm'
          }
          labels={chatLabels}
          maxLength={4000}
          messages={chatMessages}
          plugins={chatPlugins}
          status={chatStatus}
          stickToBottomKey={chatStickToBottomKey}
          toolbarStart={
            <>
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
            </>
          }
          value={message}
          onSubmit={sendChat}
          onValueChange={setMessage}
          header={header}
        />
      </section>
      <div>
        {ctaState === 'disabled_no_structure' ? (
          <Description className="mt-2" role="status">
            {t('confirmDisabledHint')}
          </Description>
        ) : null}
      </div>
    </div>
  );

  return (
    <div className="flex h-full min-h-0 w-full py-5 sm:py-7">
      {body}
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
    </div>
  );
}
