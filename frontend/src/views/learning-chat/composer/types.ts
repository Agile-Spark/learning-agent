import type { ReactNode } from 'react';
import type { ChatStatus } from '@/components/prompt-input';
import type {
  LearningChatAttachment,
  LearningChatLabels,
} from '@/views/learning-chat/message/types';

export interface LearningChatModel {
  id: string;
  label: string;
}

export interface LearningChatComposerProps {
  attachments?: readonly LearningChatAttachment[];
  footer?: ReactNode;
  inputDescriptionId?: string;
  inputLabel?: string;
  isDisabled?: boolean;
  labels: LearningChatLabels;
  maxLength?: number;
  modelId?: string;
  models?: readonly LearningChatModel[];
  onAttachmentRemove?: (attachment: LearningChatAttachment) => void;
  onFilesSelected?: (files: File[]) => void;
  onModelChange?: (modelId: string) => void;
  onStop?: () => void;
  onSubmit: (content: string) => void;
  onValueChange: (value: string) => void;
  status: ChatStatus;
  toolbarEnd?: ReactNode;
  toolbarStart?: ReactNode;
  value: string;
}
