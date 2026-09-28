import type { ReactNode } from 'react';
import type { ToolPartState } from '@/components/chat-tool';

export interface LearningChatAttachment {
  id?: string;
  mimeType?: string;
  name: string;
  size?: number;
  src?: string;
}

export interface LearningChatAvatar {
  alt?: string;
  fallback?: string;
  src?: string;
}

export interface LearningChatImage {
  alt: string;
  src: string;
}

export interface LearningChatReasoningStep {
  content: string;
  label: string;
}

export interface LearningChatReasoning {
  defaultExpanded?: boolean;
  steps: readonly LearningChatReasoningStep[];
  trigger: string;
}

export interface LearningChatTool {
  argsText?: string;
  errorText?: string;
  input?: unknown;
  output?: unknown;
  state: ToolPartState;
  toolCallId?: string;
  toolName: string;
}

export interface LearningChatToolGroup {
  active?: boolean;
  label: string;
  tools: readonly LearningChatTool[];
}

export type LearningChatSource =
  | {
      description?: string;
      sourceType: 'url';
      title?: string;
      url: string;
    }
  | {
      sourceType: 'document';
      title: string;
    };

export interface LearningChatSourceGroup {
  label: string;
  sources: readonly LearningChatSource[];
}

export type LearningChatAssistantStatus = 'complete' | 'skeleton' | 'streaming';
export type LearningChatActionsVariant = 'full' | 'minimal';

export interface LearningChatMessage {
  id: string;
  role: 'assistant' | 'user';
  actions?: LearningChatActionsVariant;
  attachments?: readonly LearningChatAttachment[];
  avatar?: LearningChatAvatar;
  content?: string;
  image?: LearningChatImage;
  listItems?: readonly string[];
  loaderLabel?: string;
  markdown?: string;
  reasoning?: LearningChatReasoning;
  showAvatar?: boolean;
  sourceGroup?: LearningChatSourceGroup;
  sources?: readonly LearningChatSource[];
  status?: LearningChatAssistantStatus;
  text?: string;
  toolGroup?: LearningChatToolGroup;
  tools?: readonly LearningChatTool[];
}

export interface LearningChatLabels {
  approve: string;
  approvalNeeded: string;
  assistantAvatar: string;
  assistantAvatarFallback: string;
  attach: string;
  copy: string;
  loading: string;
  menu: string;
  model: string;
  placeholder: string;
  regenerate: string;
  reject: string;
  removeAttachment: string;
  scrollToBottom: string;
  selectModel: string;
  send: string;
  stop: string;
  thumbsDown: string;
  thumbsUp: string;
  toolUsed: string;
}

export type LearningChatMessageAction =
  'copy' | 'regenerate' | 'thumbs-up' | 'thumbs-down' | 'menu';

export interface LearningChatRenderContext<
  TMessage extends LearningChatMessage = LearningChatMessage,
> {
  labels: LearningChatLabels;
  onMessageAction?: (
    message: TMessage,
    action: LearningChatMessageAction
  ) => void;
  onToolDecision?: (
    message: TMessage,
    tool: LearningChatTool,
    decision: 'approve' | 'reject'
  ) => void;
}

export interface LearningChatMessagePlugin<
  TMessage extends LearningChatMessage = LearningChatMessage,
> {
  id: string;
  role: LearningChatMessage['role'];
  order?: number;
  matches: (message: TMessage) => boolean;
  render: (
    message: TMessage,
    context: LearningChatRenderContext<TMessage>
  ) => ReactNode;
}
