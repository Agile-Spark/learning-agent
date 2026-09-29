'use client';

import { ChatAttachmentInput } from '@/components/chat-attachment';
import { PromptInput } from '@/components/prompt-input';
import { AttachmentList } from '@/views/learning-chat/attachments/AttachmentList';
import type { LearningChatComposerProps } from '@/views/learning-chat/composer/types';
import { Globe, Paperclip } from '@gravity-ui/icons';
import { ListBox, Select } from '@heroui/react';

export function LearningChatComposer({
  attachments = [],
  footer,
  inputDescriptionId,
  inputLabel,
  isDisabled = false,
  labels,
  maxLength,
  modelId,
  models = [],
  onAttachmentRemove,
  onFilesSelected,
  onModelChange,
  onStop,
  onSubmit,
  onValueChange,
  status,
  toolbarEnd,
  toolbarStart,
  value,
}: LearningChatComposerProps) {
  const isGenerating = status === 'submitted' || status === 'streaming';
  const canSend = Boolean(value.trim() || attachments.length);

  const handleSubmit = () => {
    if (isDisabled || status !== 'ready' || !canSend) return;
    onSubmit(value.trim());
  };

  return (
    <ChatAttachmentInput
      disabled={isGenerating || !onFilesSelected}
      onFilesSelected={onFilesSelected ?? (() => undefined)}
    >
      <PromptInput
        className="w-full"
        isDisabled={isDisabled}
        status={status}
        value={value}
        variant="secondary"
        onStop={onStop}
        onSubmit={handleSubmit}
        onValueChange={onValueChange}
      >
        <PromptInput.Shell>
          <PromptInput.Content>
            {attachments.length ? (
              <PromptInput.Attachments>
                <AttachmentList
                  attachments={attachments}
                  removeLabel={labels.removeAttachment}
                  onRemove={onAttachmentRemove}
                />
              </PromptInput.Attachments>
            ) : null}
            <PromptInput.TextArea
              aria-describedby={inputDescriptionId}
              aria-label={inputLabel}
              maxLength={maxLength}
              placeholder={labels.placeholder}
            />
          </PromptInput.Content>
          <PromptInput.Toolbar>
            <PromptInput.ToolbarStart>
              {onFilesSelected ? (
                <ChatAttachmentInput.Trigger
                  render={({ isDisabled, onPress }) => (
                    <PromptInput.Action
                      aria-label={labels.attach}
                      isDisabled={isDisabled}
                      onPress={onPress}
                    >
                      <Paperclip className="size-4" />
                    </PromptInput.Action>
                  )}
                />
              ) : null}
              {models.length ? (
                <Select
                  aria-label={labels.model}
                  isDisabled={isGenerating || !onModelChange}
                  placeholder={labels.selectModel}
                  value={modelId ?? null}
                  variant="secondary"
                  onChange={(selected) => {
                    if (typeof selected === 'string') onModelChange?.(selected);
                  }}
                >
                  <Select.Trigger className="flex items-center gap-2">
                    <Globe className="size-4 shrink-0" />
                    <Select.Value />
                    <Select.Indicator />
                  </Select.Trigger>
                  <Select.Popover>
                    <ListBox>
                      {models.map((model) => (
                        <ListBox.Item
                          key={model.id}
                          id={model.id}
                          textValue={model.label}
                        >
                          {model.label}
                          <ListBox.ItemIndicator />
                        </ListBox.Item>
                      ))}
                    </ListBox>
                  </Select.Popover>
                </Select>
              ) : null}
              {toolbarStart}
            </PromptInput.ToolbarStart>
            <PromptInput.ToolbarEnd>
              {toolbarEnd}
              <PromptInput.Send
                aria-label={isGenerating ? labels.stop : labels.send}
                isDisabled={
                  isDisabled ||
                  (isGenerating && !onStop) ||
                  (!canSend && !isGenerating)
                }
              />
            </PromptInput.ToolbarEnd>
          </PromptInput.Toolbar>
        </PromptInput.Shell>
      </PromptInput>
      {footer ? (
        <div className="mt-3" data-slot="learning-chat-footer">
          {footer}
        </div>
      ) : null}
    </ChatAttachmentInput>
  );
}
