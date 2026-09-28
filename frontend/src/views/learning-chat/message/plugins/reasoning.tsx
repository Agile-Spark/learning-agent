'use client';

import { ChainOfThought } from '@/components/chain-of-thought';
import type { LearningChatMessagePlugin } from '@/views/learning-chat/message/types';

export const reasoningMessagePlugin: LearningChatMessagePlugin = {
  id: 'assistant-reasoning',
  matches: (message) => Boolean(message.reasoning),
  order: 10,
  render: (message) =>
    message.reasoning ? (
      <ChainOfThought
        defaultExpanded={message.reasoning.defaultExpanded ?? false}
      >
        <ChainOfThought.Trigger>
          {message.reasoning.trigger}
        </ChainOfThought.Trigger>
        <ChainOfThought.Content>
          <ChainOfThought.Steps>
            {message.reasoning.steps.map((step, index) => (
              <ChainOfThought.Step
                key={`${step.label}-${index}`}
                label={step.label}
              >
                {step.content}
              </ChainOfThought.Step>
            ))}
          </ChainOfThought.Steps>
        </ChainOfThought.Content>
      </ChainOfThought>
    ) : null,
  role: 'assistant',
};
