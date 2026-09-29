import type { ReplyDraft } from '@/lib/classroom/reply-draft';
import type {
  ClassroomChatMessage,
  ClassroomNoticeKind,
  ContextMeta,
} from '@/lib/schemas/classroom';
import type { LearningChatMessage } from '@/views/learning-chat';

export interface ClassroomLearningMessage extends LearningChatMessage {
  contextMeta?: ContextMeta | null;
  kind?: 'notice' | 'turn-error';
  noticeKind?: ClassroomNoticeKind;
  noticeText?: string;
}

export function projectClassroomMessages(input: {
  draftReply: ReplyDraft | null;
  messages: ClassroomChatMessage[];
  systemLabel: string;
  teacherLabel: string;
  turnPending: boolean;
}): { messages: ClassroomLearningMessage[]; showDraft: boolean } {
  const { draftReply, messages, systemLabel, teacherLabel, turnPending } =
    input;
  const committedVisible = Boolean(
    draftReply?.completed &&
    draftReply.revealed &&
    messages.some(
      (message) =>
        message.role === 'assistant' && message.runId === draftReply.runId
    )
  );
  const showDraft = draftReply !== null && !committedVisible;
  const visibleMessages = showDraft
    ? messages.filter(
        (message) =>
          message.role !== 'assistant' || message.runId !== draftReply.runId
      )
    : messages;
  const chatMessages: ClassroomLearningMessage[] = visibleMessages.map(
    (message) => {
      if (message.role === 'notice') {
        return {
          id: message.id,
          kind: 'notice',
          noticeKind: message.noticeKind,
          noticeText: message.text,
          role: 'assistant',
        };
      }
      if (message.turnError) {
        return { id: message.id, kind: 'turn-error', role: 'assistant' };
      }
      if (message.role === 'user') {
        return { id: message.id, role: 'user', text: message.text };
      }
      return {
        id: message.id,
        role: 'assistant',
        markdown: message.text,
        contextMeta: message.contextMeta,
        avatar: {
          alt: message.role === 'system' ? systemLabel : teacherLabel,
        },
      };
    }
  );

  if (showDraft && draftReply) {
    chatMessages.push({
      id: `draft-${draftReply.messageId}`,
      role: 'assistant',
      markdown: draftReply.text,
      status: draftReply.text
        ? draftReply.completed
          ? 'complete'
          : 'streaming'
        : 'skeleton',
    });
  } else if (turnPending) {
    chatMessages.push({
      id: 'pending-turn',
      role: 'assistant',
      status: 'skeleton',
    });
  }

  return { messages: chatMessages, showDraft };
}
