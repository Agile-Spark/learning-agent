'use client';

import { ChatTool, ChatToolGroup } from '@/components/chat-tool';
import type {
  LearningChatMessage,
  LearningChatMessagePlugin,
  LearningChatRenderContext,
  LearningChatTool,
} from '@/views/learning-chat/message/types';

function renderTool(
  message: LearningChatMessage,
  tool: LearningChatTool,
  context: LearningChatRenderContext,
  key: string
) {
  const requiresAction = tool.state === 'requires-action';

  return (
    <ChatTool
      key={key}
      approveLabel={context.labels.approve}
      argsText={tool.argsText}
      defaultExpanded={requiresAction || tool.state === 'input-streaming'}
      errorText={tool.errorText}
      input={tool.input}
      output={tool.output}
      rejectLabel={context.labels.reject}
      state={tool.state}
      toolCallId={tool.toolCallId}
      toolName={tool.toolName}
      triggerPrefix={
        requiresAction ? context.labels.approvalNeeded : context.labels.toolUsed
      }
      onApprove={
        requiresAction && context.onToolDecision
          ? () => context.onToolDecision?.(message, tool, 'approve')
          : undefined
      }
      onReject={
        requiresAction && context.onToolDecision
          ? () => context.onToolDecision?.(message, tool, 'reject')
          : undefined
      }
    />
  );
}

export const toolMessagePlugins: readonly LearningChatMessagePlugin[] = [
  {
    id: 'assistant-tool-group',
    matches: (message) => Boolean(message.toolGroup),
    order: 20,
    render: (message, context) =>
      message.toolGroup ? (
        <ChatToolGroup
          active={message.toolGroup.active}
          defaultExpanded={false}
        >
          <ChatToolGroup.Trigger>
            {message.toolGroup.label}
          </ChatToolGroup.Trigger>
          <ChatToolGroup.Content>
            {message.toolGroup.tools.map((tool, index) =>
              renderTool(
                message,
                tool,
                context,
                tool.toolCallId ?? `${tool.toolName}-${index}`
              )
            )}
          </ChatToolGroup.Content>
        </ChatToolGroup>
      ) : null,
    role: 'assistant',
  },
  {
    id: 'assistant-tools',
    matches: (message) => Boolean(message.tools?.length),
    order: 30,
    render: (message, context) =>
      message.tools?.map((tool, index) =>
        renderTool(
          message,
          tool,
          context,
          tool.toolCallId ?? `${tool.toolName}-${index}`
        )
      ),
    role: 'assistant',
  },
];
