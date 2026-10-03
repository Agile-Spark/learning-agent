'use client';

import { GoalSyllabusTimeline } from '@/components/goal-syllabus';
import type { GoalCreationSession } from '@/lib/schemas/goal-creation';
import type {
  LearningChatMessage,
  LearningChatMessagePlugin,
} from '@/views/learning-chat/message/types';

export interface GoalChatMessage extends LearningChatMessage {
  syllabus?: GoalCreationSession['draft'];
}

export const goalSyllabusMessagePlugin: LearningChatMessagePlugin<GoalChatMessage> =
  {
    id: 'goal-syllabus',
    matches: (message) => Boolean(message.syllabus),
    order: 80,
    render: (message) =>
      message.syllabus ? (
        <GoalSyllabusTimeline syllabus={message.syllabus} />
      ) : null,
    role: 'assistant',
  };
