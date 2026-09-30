'use client';

import { ChatMessage } from '@/components/chat-message';
import { GoalSyllabusTimeline } from '@/components/goal-syllabus';
import type { GoalCreationSession } from '@/lib/schemas/goal-creation';

type Props = {
  turn: GoalCreationSession['turns'][number];
  syllabus?: GoalCreationSession['draft'];
};

export function GoalChatMessagePlugin({ turn, syllabus }: Props) {
  if (turn.role === 'user') {
    return (
      <ChatMessage.User>
        <ChatMessage.Bubble>
          <ChatMessage.Body>
            <ChatMessage.Content>{turn.content}</ChatMessage.Content>
          </ChatMessage.Body>
        </ChatMessage.Bubble>
      </ChatMessage.User>
    );
  }

  return (
    <ChatMessage.Assistant>
      <ChatMessage.Avatar alt="AI" />
      <ChatMessage.Bubble>
        <ChatMessage.Body>
          <ChatMessage.Content>{turn.content}</ChatMessage.Content>
          {syllabus ? <GoalSyllabusTimeline syllabus={syllabus} /> : null}
        </ChatMessage.Body>
      </ChatMessage.Bubble>
    </ChatMessage.Assistant>
  );
}
