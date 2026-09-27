import type { ComponentProps } from 'react';
import {
  PromptInputAction,
  PromptInputAttachments,
  PromptInputContent,
  PromptInputFooter,
  PromptInputRoot,
  PromptInputSend,
  PromptInputShell,
  PromptInputTextArea,
  PromptInputToolbar,
  PromptInputToolbarEnd,
  PromptInputToolbarStart,
} from '@/components/prompt-input/PromptInput';
import type {
  PromptInputQueueItem,
  PromptInputQueueItemAction,
  PromptInputQueueItemActions,
  PromptInputQueueItemAttachments,
  PromptInputQueueItemAttachmentsOverflow,
  PromptInputQueueItemBody,
  PromptInputQueueItemContent,
  PromptInputQueueItemDescription,
  PromptInputQueueItemHandle,
  PromptInputQueueItemIcon,
  PromptInputQueueItemMore,
  PromptInputQueueItemRemove,
  PromptInputQueueItemSteer,
  PromptInputQueueList,
} from '@/components/prompt-input/PromptInputQueue';
import { PromptInputQueue } from '@/components/prompt-input/PromptInputQueue';
import {
  PromptInputToken,
  PromptInputTokenInput,
  PromptInputTokens,
  PromptInputTokenSuggestions,
} from '@/components/prompt-input/PromptInputToken';

export { promptInputVariants } from '@/components/prompt-input/prompt-input.styles';
export {
  getPromptInputLineHeight,
  getPromptInputSingleLineHeight,
  isPromptInputGenerating,
  isPromptInputTextAreaExpanded,
  isPromptInputTokenInputExpanded,
  PROMPT_INPUT_INLINE_COMPACT_HEIGHT,
  resolvePromptInputStatus,
  resolvePromptInputTextAreaElement,
} from '@/components/prompt-input/prompt-input.utils';
export {
  PromptInputQueueItem,
  PromptInputQueueItemAction,
  PromptInputQueueItemActions,
  PromptInputQueueItemAttachments,
  PromptInputQueueItemAttachmentsOverflow,
  PromptInputQueueItemBody,
  PromptInputQueueItemContent,
  PromptInputQueueItemDescription,
  PromptInputQueueItemHandle,
  PromptInputQueueItemIcon,
  PromptInputQueueItemMore,
  PromptInputQueueItemRemove,
  PromptInputQueueItemSteer,
  PromptInputQueueList,
} from '@/components/prompt-input/PromptInputQueue';
export type {
  PromptInputTokenState,
  UsePromptInputTokensOptions,
} from '@/components/prompt-input/use-prompt-input-tokens';
export {
  TokenFieldValue,
  usePromptInputTokens,
} from '@/components/prompt-input/use-prompt-input-tokens';

const PromptInput = Object.assign(PromptInputRoot, {
  Action: PromptInputAction,
  Attachments: PromptInputAttachments,
  Content: PromptInputContent,
  Footer: PromptInputFooter,
  Queue: PromptInputQueue,
  Root: PromptInputRoot,
  Send: PromptInputSend,
  Shell: PromptInputShell,
  TextArea: PromptInputTextArea,
  Token: PromptInputToken,
  TokenInput: PromptInputTokenInput,
  TokenSuggestions: PromptInputTokenSuggestions,
  Tokens: PromptInputTokens,
  Toolbar: PromptInputToolbar,
  ToolbarEnd: PromptInputToolbarEnd,
  ToolbarStart: PromptInputToolbarStart,
});

export {
  PromptInput,
  PromptInputAction,
  PromptInputAttachments,
  PromptInputContent,
  PromptInputFooter,
  PromptInputQueue,
  PromptInputRoot,
  PromptInputSend,
  PromptInputShell,
  PromptInputTextArea,
  PromptInputToken,
  PromptInputTokenInput,
  PromptInputTokens,
  PromptInputTokenSuggestions,
  PromptInputToolbar,
  PromptInputToolbarEnd,
  PromptInputToolbarStart,
};

export type { PromptInputVariants } from '@/components/prompt-input/prompt-input.styles';
export type { ChatStatus } from '@/components/prompt-input/prompt-input.types';
export type {
  PromptInputActionProps,
  PromptInputAttachmentsProps,
  PromptInputContentProps,
  PromptInputFooterProps,
  PromptInputProps,
  PromptInputRootProps,
  PromptInputSendProps,
  PromptInputShellProps,
  PromptInputTextAreaProps,
  PromptInputToolbarEndProps,
  PromptInputToolbarProps,
  PromptInputToolbarStartProps,
} from '@/components/prompt-input/PromptInput';
export type {
  PromptInputQueueItemActionProps,
  PromptInputQueueItemActionsProps,
  PromptInputQueueItemAttachmentsOverflowProps,
  PromptInputQueueItemAttachmentsProps,
  PromptInputQueueItemBodyProps,
  PromptInputQueueItemContentProps,
  PromptInputQueueItemDescriptionProps,
  PromptInputQueueItemHandleProps,
  PromptInputQueueItemIconProps,
  PromptInputQueueItemMoreProps,
  PromptInputQueueItemProps,
  PromptInputQueueItemRemoveProps,
  PromptInputQueueItemSteerProps,
  PromptInputQueueListProps,
  PromptInputQueueProps,
  QueueActionsVisibility,
} from '@/components/prompt-input/PromptInputQueue';
export type {
  PromptInputTokenInputProps,
  PromptInputTokenProps,
  PromptInputTokensProps,
  PromptInputTokenSuggestionsProps,
} from '@/components/prompt-input/PromptInputToken';

export type PromptInput = {
  ActionProps: ComponentProps<typeof PromptInputAction>;
  AttachmentsProps: ComponentProps<typeof PromptInputAttachments>;
  ContentProps: ComponentProps<typeof PromptInputContent>;
  FooterProps: ComponentProps<typeof PromptInputFooter>;
  Props: ComponentProps<typeof PromptInputRoot>;
  QueueItemActionProps: ComponentProps<typeof PromptInputQueueItemAction>;
  QueueItemActionsProps: ComponentProps<typeof PromptInputQueueItemActions>;
  QueueItemAttachmentsOverflowProps: ComponentProps<
    typeof PromptInputQueueItemAttachmentsOverflow
  >;
  QueueItemAttachmentsProps: ComponentProps<
    typeof PromptInputQueueItemAttachments
  >;
  QueueItemBodyProps: ComponentProps<typeof PromptInputQueueItemBody>;
  QueueItemContentProps: ComponentProps<typeof PromptInputQueueItemContent>;
  QueueItemDescriptionProps: ComponentProps<
    typeof PromptInputQueueItemDescription
  >;
  QueueItemHandleProps: ComponentProps<typeof PromptInputQueueItemHandle>;
  QueueItemIconProps: ComponentProps<typeof PromptInputQueueItemIcon>;
  QueueItemMoreProps: ComponentProps<typeof PromptInputQueueItemMore>;
  QueueItemProps: ComponentProps<typeof PromptInputQueueItem>;
  QueueItemRemoveProps: ComponentProps<typeof PromptInputQueueItemRemove>;
  QueueItemSteerProps: ComponentProps<typeof PromptInputQueueItemSteer>;
  QueueListProps: ComponentProps<typeof PromptInputQueueList>;
  QueueProps: ComponentProps<typeof PromptInputQueue>;
  RootProps: ComponentProps<typeof PromptInputRoot>;
  SendProps: ComponentProps<typeof PromptInputSend>;
  ShellProps: ComponentProps<typeof PromptInputShell>;
  TextAreaProps: ComponentProps<typeof PromptInputTextArea>;
  TokenInputProps: ComponentProps<typeof PromptInputTokenInput>;
  TokenProps: ComponentProps<typeof PromptInputToken>;
  TokensProps: ComponentProps<typeof PromptInputTokens>;
  TokenSuggestionsProps: ComponentProps<typeof PromptInputTokenSuggestions>;
  ToolbarEndProps: ComponentProps<typeof PromptInputToolbarEnd>;
  ToolbarProps: ComponentProps<typeof PromptInputToolbar>;
  ToolbarStartProps: ComponentProps<typeof PromptInputToolbarStart>;
};
