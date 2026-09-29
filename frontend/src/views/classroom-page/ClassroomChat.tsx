'use client';

import { useEffect, useState } from 'react';
import { useTranslations } from 'next-intl';
import { ChatMessage } from '@/components/chat-message';
import type { ReplyDraft } from '@/lib/classroom/reply-draft';
import type { ComposerCapabilities } from '@/lib/classroom/session-store';
import type {
  ClassroomChatMessage,
  ClassroomNoticeKind,
  ContextMeta,
} from '@/lib/schemas/classroom';
import {
  type ClassroomLearningMessage,
  projectClassroomMessages,
} from '@/views/classroom-page/classroom-chat-messages';
import {
  LearningChat,
  type LearningChatLabels,
  type LearningChatMessagePlugin,
} from '@/views/learning-chat';
import { Button, Chip, Disclosure } from '@heroui/react';

const CITATION_PREVIEW_LIMIT = 3;

interface Props {
  capabilities: ComposerCapabilities;
  draftReply: ReplyDraft | null;
  helping: boolean;
  messages: ClassroomChatMessage[];
  onDraftFinished: (runId: string, messageId: string) => void;
  onHelp: () => void;
  onStop: () => void;
  onSubmit: (message: string) => Promise<boolean>;
  stopping: boolean;
  submitting: boolean;
  turnPending: boolean;
}

function CitationBlock({ meta }: { meta: ContextMeta }) {
  const t = useTranslations('classroom');
  const [showAll, setShowAll] = useState(false);
  const previews = meta.reference_preview ?? [];
  if (previews.length === 0) return null;

  const visible = showAll
    ? previews
    : previews.slice(0, CITATION_PREVIEW_LIMIT);

  return (
    <Disclosure>
      <Disclosure.Heading>
        <Button slot="trigger" size="sm" variant="ghost">
          {t('citationLabel')}
          <Disclosure.Indicator />
        </Button>
      </Disclosure.Heading>
      <Disclosure.Content>
        <Disclosure.Body className="grid gap-2">
          {visible.map((item, index) => (
            <div
              key={`${item.role}-${index}`}
              className="border-s-2 border-border ps-3"
            >
              <p className="text-sm">{item.text_preview}</p>
              <p className="mt-0.5 text-xs text-muted">
                {item.role === 'user'
                  ? t('citationRoleUser')
                  : t('citationRoleAssistant')}
              </p>
            </div>
          ))}
          {!showAll && previews.length > CITATION_PREVIEW_LIMIT ? (
            <Button size="sm" variant="ghost" onPress={() => setShowAll(true)}>
              {t('citationShowAll')}
            </Button>
          ) : null}
        </Disclosure.Body>
      </Disclosure.Content>
    </Disclosure>
  );
}

export function ClassroomChat({
  capabilities,
  draftReply,
  helping,
  messages,
  onDraftFinished,
  onHelp,
  onStop,
  onSubmit,
  stopping,
  submitting,
  turnPending,
}: Props) {
  const t = useTranslations('classroom');
  const [value, setValue] = useState('');

  useEffect(() => {
    if (draftReply?.completed && !draftReply.revealed) {
      onDraftFinished(draftReply.runId, draftReply.messageId);
    }
  }, [draftReply, onDraftFinished]);

  const { messages: chatMessages, showDraft } = projectClassroomMessages({
    draftReply,
    messages,
    systemLabel: t('system'),
    teacherLabel: t('teacher'),
    turnPending,
  });

  const noticeLabel = (kind: ClassroomNoticeKind | undefined) =>
    kind === 't05_a'
      ? t('noticeT05A')
      : kind === 't05_b'
        ? t('noticeT05B')
        : kind === 'limited_help'
          ? t('noticeLimitedHelp')
          : t('noticeGeneric');

  const plugins: LearningChatMessagePlugin<ClassroomLearningMessage>[] = [
    {
      id: 'classroom-context',
      role: 'assistant',
      order: 55,
      matches: (message) => Boolean(message.contextMeta),
      render: (message) => (
        <>
          {message.contextMeta?.context_used ? (
            <Chip size="sm" variant="soft">
              {t('contextUsed')}
            </Chip>
          ) : null}
          {message.contextMeta ? (
            <CitationBlock meta={message.contextMeta} />
          ) : null}
        </>
      ),
    },
    {
      id: 'classroom-notice',
      role: 'assistant',
      matches: (message) => message.kind === 'notice',
      render: (message) => (
        <div role="status">
          <Chip size="sm" variant="soft">
            {noticeLabel(message.noticeKind)}
          </Chip>
          <p className="mt-1 text-sm leading-relaxed whitespace-pre-wrap">
            {message.noticeText}
          </p>
        </div>
      ),
    },
    {
      id: 'classroom-turn-error',
      role: 'assistant',
      matches: (message) => message.kind === 'turn-error',
      render: () => (
        <ChatMessage.Content role="alert">
          {t('turnFailed')}
        </ChatMessage.Content>
      ),
    },
  ];

  const labels: LearningChatLabels = {
    approve: t('chatLabels.approve'),
    approvalNeeded: t('chatLabels.approvalNeeded'),
    assistantAvatar: t('teacher'),
    assistantAvatarFallback: t('teacher').slice(0, 1),
    attach: t('chatLabels.attach'),
    copy: t('chatLabels.copy'),
    loading: t('turnLoading'),
    menu: t('chatLabels.menu'),
    model: t('chatLabels.model'),
    placeholder: t('inputPlaceholder'),
    regenerate: t('chatLabels.regenerate'),
    reject: t('chatLabels.reject'),
    removeAttachment: t('chatLabels.removeAttachment'),
    scrollToBottom: t('chatLabels.scrollToBottom'),
    selectModel: t('chatLabels.selectModel'),
    send: t('send'),
    stop: t('stop'),
    thumbsDown: t('chatLabels.thumbsDown'),
    thumbsUp: t('chatLabels.thumbsUp'),
    toolUsed: t('chatLabels.toolUsed'),
  };

  const sendBlocked = !capabilities.canSend || submitting || helping;
  const helpBlocked =
    (!capabilities.canHelp && !capabilities.helpGuidesStop) ||
    helping ||
    submitting ||
    stopping;
  const sendReason =
    capabilities.sendDisabledReason === 'approval'
      ? t('sendDisabledApproval')
      : capabilities.sendDisabledReason === 'active' ||
          capabilities.sendDisabledReason === 'recovering'
        ? t('sendDisabledActive')
        : capabilities.sendDisabledReason === 'restoring'
          ? t('restoring')
          : null;

  const handleSubmit = async (text: string) => {
    if (sendBlocked) return;
    if (await onSubmit(text)) setValue('');
  };

  return (
    <LearningChat
      className="flex-1"
      emptyState={
        !turnPending && !showDraft ? (
          <p className="py-10 text-center text-sm text-muted" role="status">
            {t('messagesEmpty')}
          </p>
        ) : null
      }
      isDisabled={sendBlocked}
      inputDescriptionId={sendReason ? 'composer-send-reason' : undefined}
      inputLabel={t('inputLabel')}
      labels={labels}
      messages={chatMessages}
      plugins={plugins}
      status="ready"
      stickToBottomKey={`${chatMessages.length}:${draftReply?.text.length ?? 0}`}
      toolbarStart={
        <>
          <Button
            size="sm"
            variant="secondary"
            isDisabled={helpBlocked}
            onPress={onHelp}
          >
            {helping ? t('helping') : t('help')}
          </Button>
          {capabilities.stopLabel !== 'hidden' ? (
            <Button
              size="sm"
              variant="secondary"
              isDisabled={stopping || capabilities.stopLabel === 'stopping'}
              onPress={onStop}
            >
              {capabilities.stopLabel === 'stopping' || stopping
                ? t('stopping')
                : t('stop')}
            </Button>
          ) : null}
          <Button size="sm" variant="outline" isDisabled>
            {t('voiceWithSoon')}
          </Button>
        </>
      }
      value={value}
      onSubmit={(text) => void handleSubmit(text)}
      onValueChange={setValue}
    />
  );
}
