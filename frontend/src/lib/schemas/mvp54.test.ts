import { describe, expect, it } from 'vitest';
import {
  containsMockProfileSummary,
  profileSummaryText,
} from '@/lib/profile-display';
import {
  canShowConfirmPage,
  diagnosticFinishResponseSchema,
  diagnosticSessionResponseSchema,
  followupQuestionText,
  planRefineResponseSchema,
  syllabusIsComplete,
  visibleDiagnosticQuestion,
} from '@/lib/schemas/goals';
import { isPracticeSystemFault } from '@/lib/schemas/practices';

const draft = {
  title: '课',
  nodes: [
    {
      node_id: 'n1',
      order: 1,
      title: '第一节',
      lesson_script:
        '这一节要讲清楚核心概念，并举一个能动手跟做的小例子，帮助建立直觉，再总结本节要点。',
    },
  ],
  completion_project:
    '完成一个小练习，写明输入输出与验收标准，并能解释关键步骤。',
};

describe('课纲确认相位', () => {
  it('缺路径、课堂稿或完成项目时不能保存', () => {
    expect(syllabusIsComplete(draft)).toBe(true);
    expect(
      syllabusIsComplete({
        ...draft,
        nodes: [{ ...draft.nodes[0]!, lesson_script: '   ' }],
      })
    ).toBe(false);
    expect(
      syllabusIsComplete({
        ...draft,
        nodes: [{ ...draft.nodes[0]!, lesson_script: '太短了还不够一节课' }],
      })
    ).toBe(false);
    expect(syllabusIsComplete({ ...draft, completion_project: '' })).toBe(
      false
    );
    expect(
      syllabusIsComplete({ ...draft, completion_project: '太短' })
    ).toBe(false);
    expect(syllabusIsComplete({ ...draft, nodes: [] })).toBe(false);
  });

  it('生成中和失败不进入可确认页', () => {
    expect(canShowConfirmPage({ phase: 'generating', plan: null })).toBe(false);
    expect(canShowConfirmPage({ phase: 'generation_failed', plan: null })).toBe(
      false
    );
    expect(
      canShowConfirmPage({
        phase: 'awaiting_confirmation',
        plan: draft,
      })
    ).toBe(true);
  });

  it('方式 C 未更新时不把回复当成新草稿', () => {
    const parsed = planRefineResponseSchema.parse({
      goal_id: 'goal_1',
      goal_status: 'awaiting_confirmation',
      phase: 'awaiting_confirmation',
      plan: draft,
      confirmable: true,
      updated: false,
      assistant_message: '这句话只是聊天。',
      request_id: 'req_1',
    });
    expect(parsed.updated).toBe(false);
    expect(parsed.assistant_message).toContain('聊天');
  });

  it('空白追问文本不当作成功题目', () => {
    expect(followupQuestionText({ question: '  ' })).toBeNull();
    expect(followupQuestionText({ question: '你用过 API 吗？' })).toBe(
      '你用过 API 吗？'
    );
  });

  it('把接口 current_item.stem 当作下一题', () => {
    const parsed = diagnosticSessionResponseSchema.parse({
      goal_id: 'goal_1',
      goal_status: 'diagnosing',
      answered_count: 1,
      current_item: {
        question_id: 'fu_1',
        stem: '你做过检索吗？',
        order: 2,
        skill_theme: 'followup',
        item_type: 'short_text',
      },
      request_id: 'req_1',
    });
    expect(parsed.current_question?.question).toBe('你做过检索吗？');
    expect(parsed.current_question?.question_id).toBe('fu_1');
  });

  it('作答结果没有下一题时，改用追问快照里的新题', () => {
    const answered = {
      goal_id: 'goal_1',
      goal_status: 'diagnosing' as const,
      question_id: 'fu_1',
      answered_count: 2,
      required_question_count: undefined,
      session_status: undefined,
      counted: undefined,
      current_question: null,
      next_question: null,
      request_id: 'req_1',
    };
    const previous = { question_id: 'fu_1', question: '你做过检索吗？' };
    const next = { question_id: 'fu_2', question: '检索结果怎么拼进提示词？' };
    expect(
      visibleDiagnosticQuestion({
        sessionQuestion: previous,
        answer: answered,
      })
    ).toBeNull();
    expect(
      visibleDiagnosticQuestion({
        sessionQuestion: next,
        answer: answered,
      })?.question
    ).toBe('检索结果怎么拼进提示词？');
  });
});

describe('练习系统异常', () => {
  it('超时和 503 是系统异常，检查未通过不是', () => {
    expect(isPracticeSystemFault({ runStatus: 'timeout' })).toBe(true);
    expect(isPracticeSystemFault({ runStatus: 'unknown' })).toBe(true);
    expect(
      isPracticeSystemFault({ httpStatus: 503, code: 'SANDBOX_UNAVAILABLE' })
    ).toBe(true);
    expect(
      isPracticeSystemFault({ runStatus: 'failed', code: 'NO_CHECKS_PROVIDED' })
    ).toBe(false);
    expect(isPracticeSystemFault({ runStatus: 'succeeded' })).toBe(false);
  });
});

describe('结束诊断响应', () => {
  it('接受 GoalResponse 的 id 与 status', () => {
    const parsed = diagnosticFinishResponseSchema.parse({
      id: 'goal_1',
      owner_user_id: 'user_1',
      raw_text: '学会用 Python 调 HTTP API',
      status: 'generating',
      course_version_id: null,
      parsed_fields: {},
      plan_json: null,
      learning_progress: null,
      created_at: '2026-09-19T00:00:00Z',
      updated_at: '2026-09-19T00:00:00Z',
    });
    expect(parsed.goal_id).toBe('goal_1');
    expect(parsed.goal_status).toBe('generating');
  });
});

describe('画像摘要', () => {
  it('不展示 T1.2 mock regenerate', () => {
    expect(containsMockProfileSummary('T1.2 mock regenerate; no LLM')).toBe(
      true
    );
    const text = profileSummaryText({
      profile_json: { summary: 'T1.2 mock regenerate; no LLM' },
      tech_basics: {},
      preferences: {},
    });
    expect(text ?? '').not.toContain('T1.2 mock regenerate');
  });
});
