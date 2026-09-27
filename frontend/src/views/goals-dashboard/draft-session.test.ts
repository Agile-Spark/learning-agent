import { describe, expect, it } from 'vitest';
import {
  type DraftSnapshot,
  draftStorageKey,
  goalSearchHref,
  isDashboardDraftStatus,
  mergeRestoredThread,
  readDraftSnapshot,
  readGoalParam,
  settledMessages,
  writeDraftSnapshot,
} from '@/views/goals-dashboard/draft-session';

function memoryStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => {
      data.set(key, value);
    },
  };
}

const snapshot: DraftSnapshot = {
  version: 1,
  goalId: 'goal_1',
  messages: [
    { id: 'u1', role: 'user', text: '学会 Python' },
    { id: 'a1', role: 'assistant', text: '先说说你的基础' },
  ],
  currentQuestion: { question_id: 'q1', question: '先说说你的基础' },
  answeredCount: 1,
  requiredCount: 6,
  quotaReached: false,
  composer: '',
};

describe('goals dashboard draft session', () => {
  it('keeps the draft goal in the page query', () => {
    expect(readGoalParam(new URLSearchParams('goal=goal_1'))).toBe('goal_1');
    expect(readGoalParam(new URLSearchParams('goal=%20'))).toBeNull();
    expect(goalSearchHref('/', 'goal_1')).toBe('/?goal=goal_1');
  });

  it('round-trips a snapshot and ignores another goal or corrupt text', () => {
    const storage = memoryStorage();
    writeDraftSnapshot(storage, snapshot);
    expect(readDraftSnapshot(storage, 'goal_1')).toEqual(snapshot);
    expect(readDraftSnapshot(storage, 'goal_2')).toBeNull();
    storage.setItem(draftStorageKey('goal_1'), '{');
    expect(readDraftSnapshot(storage, 'goal_1')).toBeNull();
  });

  it('drops in-flight bubbles from the saved thread', () => {
    expect(
      settledMessages([
        { id: 'u1', role: 'user', text: '目标' },
        { id: 'a1', role: 'assistant', text: '', pending: true },
        { id: 'a2', role: 'assistant', text: '  ', streaming: true },
        { id: 'a3', role: 'assistant', text: '下一题' },
      ])
    ).toEqual([
      { id: 'u1', role: 'user', text: '目标' },
      { id: 'a3', role: 'assistant', text: '下一题' },
    ]);
  });

  it('rebuilds the thread from the goal when nothing was cached', () => {
    const merged = mergeRestoredThread({
      cached: [],
      rawText: '学会 Python',
      createdAck: '已记下',
      question: { question_id: 'q2', question: '你每天能学多久？' },
      quotaReached: false,
      quotaHint: '已达上限',
    });
    expect(merged.messages.map((message) => message.text)).toEqual([
      '学会 Python',
      '已记下',
      '你每天能学多久？',
    ]);
    expect(merged.currentQuestion?.question_id).toBe('q2');
  });

  it('keeps a cached thread and does not repeat the current question', () => {
    const merged = mergeRestoredThread({
      cached: snapshot.messages,
      rawText: '学会 Python',
      createdAck: '已记下',
      question: { question_id: 'q9', question: '先说说你的基础' },
      quotaReached: false,
      quotaHint: '已达上限',
    });
    expect(merged.messages).toEqual(snapshot.messages);
    expect(merged.currentQuestion?.question_id).toBe('q9');
  });

  it('appends the quota hint once and clears the current question', () => {
    const first = mergeRestoredThread({
      cached: snapshot.messages,
      rawText: '学会 Python',
      createdAck: '已记下',
      question: snapshot.currentQuestion,
      quotaReached: true,
      quotaHint: '已达上限',
    });
    const second = mergeRestoredThread({
      cached: first.messages,
      rawText: '学会 Python',
      createdAck: '已记下',
      question: null,
      quotaReached: true,
      quotaHint: '已达上限',
    });
    expect(
      second.messages.filter((message) => message.text === '已达上限')
    ).toHaveLength(1);
    expect(second.currentQuestion).toBeNull();
  });

  it('treats only the intake statuses as a resumable draft', () => {
    expect(isDashboardDraftStatus('diagnosing')).toBe(true);
    expect(isDashboardDraftStatus('draft')).toBe(true);
    expect(isDashboardDraftStatus('generating')).toBe(false);
    expect(isDashboardDraftStatus('active')).toBe(false);
  });
});
