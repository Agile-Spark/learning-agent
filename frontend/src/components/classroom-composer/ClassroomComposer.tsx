'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import type { ChatStatus } from '@/components/prompt-input';
import { PromptInput } from '@/components/prompt-input';
import type { ComposerCapabilities } from '@/lib/classroom/session-store';
import { Button, Chip, Description } from '@heroui/react';

type Props = {
  capabilities: ComposerCapabilities;
  submitting?: boolean;
  helping?: boolean;
  stopping?: boolean;
  onSubmit: (message: string) => Promise<boolean>;
  onHelp: () => void;
  onStop: () => void;
};

export function ClassroomComposer({
  capabilities,
  submitting = false,
  helping = false,
  stopping = false,
  onSubmit,
  onHelp,
  onStop,
}: Props) {
  const t = useTranslations('classroom');
  const [draft, setDraft] = useState('');

  const sendBlocked = !capabilities.canSend || submitting || helping;
  const helpBlocked =
    (!capabilities.canHelp && !capabilities.helpGuidesStop) ||
    helping ||
    submitting ||
    stopping;
  const showStop = capabilities.stopLabel !== 'hidden';
  const status: ChatStatus = submitting ? 'submitted' : 'ready';

  const sendReason =
    capabilities.sendDisabledReason === 'approval'
      ? t('sendDisabledApproval')
      : capabilities.sendDisabledReason === 'active' ||
          capabilities.sendDisabledReason === 'recovering'
        ? t('sendDisabledActive')
        : capabilities.sendDisabledReason === 'restoring'
          ? t('restoring')
          : null;

  const handleSubmit = async () => {
    const text = draft.trim();
    if (!text || sendBlocked) {
      return;
    }
    if (await onSubmit(text)) {
      setDraft('');
    }
  };

  return (
    <div className="grid gap-3">
      {capabilities.statusPillKey ? (
        <Chip role="status" size="sm" variant="soft">
          {t(`statusPill.${capabilities.statusPillKey}`)}
        </Chip>
      ) : null}
      <PromptInput
        isDisabled={sendBlocked}
        status={status}
        value={draft}
        onSubmit={() => void handleSubmit()}
        onValueChange={setDraft}
      >
        <PromptInput.Shell>
          <PromptInput.Content>
            <PromptInput.TextArea
              id="classroom-input"
              aria-describedby={sendReason ? 'composer-send-reason' : undefined}
              aria-label={t('inputLabel')}
              placeholder={t('inputPlaceholder')}
            />
          </PromptInput.Content>
          <PromptInput.Toolbar>
            <PromptInput.ToolbarStart>
              <Button
                size="sm"
                variant="secondary"
                isDisabled={helpBlocked}
                onPress={onHelp}
              >
                {helping ? t('helping') : t('help')}
              </Button>
              {showStop ? (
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
            </PromptInput.ToolbarStart>
            <PromptInput.ToolbarEnd>
              <PromptInput.Send aria-label={t('send')} />
            </PromptInput.ToolbarEnd>
          </PromptInput.Toolbar>
        </PromptInput.Shell>
      </PromptInput>
      {sendReason ? (
        <Description id="composer-send-reason">{sendReason}</Description>
      ) : null}
    </div>
  );
}
