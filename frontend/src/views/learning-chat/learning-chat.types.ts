import type { ReactNode } from 'react';
import type { LearningChatComposerProps } from './composer/types';
import type {
  LearningChatLabels,
  LearningChatMessage,
  LearningChatMessagePlugin,
  LearningChatRenderContext,
} from './message/types';

export interface LearningChatProps<
  TMessage extends LearningChatMessage = LearningChatMessage,
> extends LearningChatComposerProps {
  className?: string;
  emptyState?: ReactNode;
  labels: LearningChatLabels;
  messages: readonly TMessage[];
  onMessageAction?: LearningChatRenderContext<TMessage>['onMessageAction'];
  onToolDecision?: LearningChatRenderContext<TMessage>['onToolDecision'];
  plugins?: readonly LearningChatMessagePlugin<TMessage>[];
  stickToBottomKey?: string;
  header?: ReactNode;
}

export type {
  LearningChatLabels,
  LearningChatMessage,
  LearningChatMessagePlugin,
  LearningChatRenderContext,
} from './message/types';
