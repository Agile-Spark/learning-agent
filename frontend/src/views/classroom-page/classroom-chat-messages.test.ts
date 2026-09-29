import { describe, expect, it } from 'vitest';
import type { ReplyDraft } from '@/lib/classroom/reply-draft';
import type { ClassroomChatMessage } from '@/lib/schemas/classroom';
import { projectClassroomMessages } from '@/views/classroom-page/classroom-chat-messages';

const draft: ReplyDraft = {
  attemptNo: 1,
  messageId: 'draft-1',
  runId: 'run-1',
  seq: 4,
  text: '流式回答',
};

const committed: ClassroomChatMessage = {
  id: 'committed-1',
  role: 'assistant',
  runId: 'run-1',
  text: '最终回答',
};

const base = {
  systemLabel: '系统',
  teacherLabel: '老师',
  turnPending: false,
};

describe('classroom LearningChat messages', () => {
  it('shows the stream until the matching committed reply is revealed', () => {
    const streaming = projectClassroomMessages({
      ...base,
      draftReply: draft,
      messages: [committed],
    });
    expect(streaming.messages).toHaveLength(1);
    expect(streaming.messages[0]).toMatchObject({
      id: 'draft-draft-1',
      markdown: '流式回答',
      status: 'streaming',
    });

    const revealed = projectClassroomMessages({
      ...base,
      draftReply: { ...draft, completed: true, revealed: true },
      messages: [committed],
    });
    expect(revealed.messages.map((message) => message.id)).toEqual([
      'committed-1',
    ]);
  });

  it('keeps the draft visible until committed history arrives', () => {
    const result = projectClassroomMessages({
      ...base,
      draftReply: { ...draft, completed: true, revealed: true },
      messages: [],
    });
    expect(result.messages[0]).toMatchObject({
      markdown: '流式回答',
      status: 'complete',
    });
  });

  it('preserves notices, context metadata, and a pending reply', () => {
    const contextMeta = {
      context_used: true,
      recent_turns_injected: 1,
      truncated: false,
      current_message_included: true,
      reference_preview: [],
      degraded: false,
    };
    const result = projectClassroomMessages({
      ...base,
      draftReply: null,
      messages: [
        { id: 'notice-1', role: 'notice', text: '提示', noticeKind: 't05_a' },
        { ...committed, contextMeta },
      ],
      turnPending: true,
    });
    expect(result.messages[0]).toMatchObject({
      kind: 'notice',
      noticeKind: 't05_a',
      noticeText: '提示',
    });
    expect(result.messages[1]?.contextMeta).toEqual(contextMeta);
    expect(result.messages[2]).toMatchObject({ status: 'skeleton' });
  });
});
