import { describe, expect, it } from 'vitest';
import { parseErrorBody } from '@/lib/api/errors';
import { messageForErrorCode } from '@/lib/i18n';
import {
  canEnterClassroom,
  classroomHelpResponseSchema,
  classroomHistoryResponseSchema,
  classroomSseEnvelopeSchema,
  classroomThreadResponseSchema,
  classroomTurnResponseSchema,
  goalResponseSchema,
  goalUiPhase,
  historyEventsToMessages,
  isPrimaryClassroomPhase,
  isTerminalRunStatus,
  meSchema,
  normalizeIntensity,
  planPreviewResponseSchema,
  pointsSchema,
  practiceListResponseSchema,
  practiceRunResponseSchema,
  profileChatTurnResponseSchema,
  profileConfirmCtaVisible,
  profileConfirmResponseSchema,
  profileRolePutSchema,
  profileSchema,
  resolveProfileConfirmCtaState,
} from '@/lib/schemas';

describe('meSchema', () => {
  it('接受最小 Me 响应', () => {
    expect(
      meSchema.parse({
        user_id: 'usr_1',
        workspace_id: 'usr_1',
      })
    ).toEqual({
      user_id: 'usr_1',
      workspace_id: 'usr_1',
    });
  });

  it('接受可空昵称', () => {
    const parsed = meSchema.parse({
      user_id: 'usr_1',
      display_name: null,
      email: null,
      workspace_id: 'usr_1',
    });
    expect(parsed.display_name).toBeNull();
  });
});

describe('profileSchema', () => {
  it('未设角色时 role 可为 null', () => {
    const parsed = profileSchema.parse({
      user_id: 'usr_1',
      role: null,
    });
    expect(parsed.role).toBeNull();
    expect(parsed.profile_version).toBe(0);
    expect(parsed.tech_basics).toEqual({});
  });
});

describe('profileRolePutSchema', () => {
  it('接受预置角色', () => {
    expect(
      profileRolePutSchema.parse({ preset: 'frontend_developer' })
    ).toEqual({ preset: 'frontend_developer' });
  });

  it('自定义角色要求 label 长度', () => {
    expect(() =>
      profileRolePutSchema.parse({
        preset: 'custom',
        custom_label: 'a',
      })
    ).toThrow();
  });
});

describe('profileChatTurnResponseSchema', () => {
  it('校验一轮 Chat 响应（含 pending_draft）', () => {
    const parsed = profileChatTurnResponseSchema.parse({
      user_message: '我喜欢 Python',
      assistant_message: '好的，已记下。',
      profile: {
        user_id: 'usr_1',
        role: 'ai_developer',
        profile_version: 1,
        profile_json: { chat_turn_count: 1 },
        pending_draft: {
          has_structure: true,
          notes: '偏好 Python',
          source_turn_id: 'pturn_1',
        },
      },
      suggested_profile_updates: {
        preferences: { language: 'Python' },
        schema_version: 'SuggestedProfileUpdatesV1',
      },
      pending_draft: {
        has_structure: true,
        notes: '偏好 Python',
        source_turn_id: 'pturn_1',
      },
    });
    expect(parsed.assistant_message).toContain('记下');
    expect(parsed.profile.role).toBe('ai_developer');
    expect(parsed.pending_draft?.has_structure).toBe(true);
  });

  it('C-t1 与 CTA 状态机', () => {
    expect(
      profileConfirmCtaVisible({
        user_id: 'u',
        role: null,
        profile_json: { chat_turn_count: 2 },
        tech_basics: {},
        preferences: {},
        profile_version: 0,
      })
    ).toBe(false);
    expect(
      profileConfirmCtaVisible({
        user_id: 'u',
        role: 'ai_developer',
        profile_json: { chat_turn_count: 1 },
        tech_basics: {},
        preferences: {},
        profile_version: 1,
        pending_draft: { has_structure: false },
      })
    ).toBe(true);
    expect(
      resolveProfileConfirmCtaState({
        profile: {
          user_id: 'u',
          role: 'ai_developer',
          profile_json: { chat_turn_count: 1 },
          tech_basics: {},
          preferences: {},
          profile_version: 1,
          pending_draft: { has_structure: true },
        },
        busy: false,
        saving: false,
        confirmedHold: false,
        error: null,
      })
    ).toBe('ready');
  });

  it('解析 confirm 响应', () => {
    const parsed = profileConfirmResponseSchema.parse({
      profile: {
        user_id: 'usr_1',
        role: 'ai_developer',
        profile_version: 2,
        pending_draft: { has_structure: false },
      },
      confirmed: true,
      request_id: 'req_c',
    });
    expect(parsed.profile.profile_version).toBe(2);
  });
});

describe('pointsSchema', () => {
  it('接受积分展示字段', () => {
    expect(pointsSchema.parse({ earned: 10, remaining: 8 })).toMatchObject({
      earned: 10,
      remaining: 8,
      currency: 'points',
    });
  });
});

describe('goal schemas', () => {
  it('解析 Goal 最小响应', () => {
    const parsed = goalResponseSchema.parse({
      id: 'goal_1',
      owner_user_id: 'usr_1',
      raw_text: 'Learn RAG',
      status: 'draft',
    });
    expect(parsed.status).toBe('draft');
    expect(parsed.parsed_fields).toEqual({});
  });

  it('解析 Goal 含 learning_progress null', () => {
    const parsed = goalResponseSchema.parse({
      id: 'goal_1',
      owner_user_id: 'usr_1',
      raw_text: 'Learn RAG',
      status: 'active',
      learning_progress: null,
    });
    expect(parsed.learning_progress).toBeNull();
  });

  it('goalUiPhase 按状态机映射', () => {
    expect(goalUiPhase('draft')).toBe('other');
    expect(goalUiPhase('clarifying')).toBe('other');
    expect(goalUiPhase('diagnosing')).toBe('diagnostic');
    expect(goalUiPhase('generating')).toBe('generating');
    expect(goalUiPhase('generation_failed')).toBe('generation_failed');
    expect(goalUiPhase('plan_ready')).toBe('other');
    expect(goalUiPhase('awaiting_confirmation')).toBe('confirm');
    expect(goalUiPhase('active')).toBe('active');
    expect(goalUiPhase('paused')).toBe('other');
  });

  it('仅 active 可进入课堂', () => {
    expect(canEnterClassroom('active')).toBe(true);
    expect(canEnterClassroom('awaiting_confirmation')).toBe(false);
    expect(canEnterClassroom('plan_ready')).toBe(false);
  });

  it('解析计划预览：生成中与失败都不可确认', () => {
    const generating = planPreviewResponseSchema.parse({
      goal_id: 'goal_1',
      goal_status: 'generating',
      phase: 'generating',
      plan: null,
      confirmable: false,
      request_id: 'req_1',
    });
    expect(generating.plan).toBeNull();
    expect(generating.confirmable).toBe(false);

    const failed = planPreviewResponseSchema.parse({
      goal_id: 'goal_1',
      goal_status: 'generation_failed',
      phase: 'generation_failed',
      plan: {
        title: '旧稿',
        nodes: [
          {
            node_id: 'n1',
            order: 1,
            title: '旧节点',
            lesson_script: '这是已经放弃的课堂稿，不应再出现在确认页。',
          },
        ],
        completion_project: '旧项目',
      },
      confirmable: true,
      request_id: 'req_2',
    });
    expect(failed.plan).toBeNull();
    expect(failed.confirmable).toBe(false);
  });

  it('解析待确认草稿且不含目录课', () => {
    const parsed = planPreviewResponseSchema.parse({
      goal_id: 'goal_1',
      goal_status: 'awaiting_confirmation',
      phase: 'awaiting_confirmation',
      plan: {
        title: '学 API',
        nodes: [
          {
            node_id: 'n1',
            order: 1,
            title: '请求',
            lesson_script: '讲清一次 HTTP 请求怎么发出、怎么读状态码。',
          },
        ],
        completion_project: '写一个会处理错误状态的小客户端。',
      },
      confirmable: true,
      request_id: 'req_1',
    });
    expect(parsed.plan?.nodes).toHaveLength(1);
    expect(parsed.plan?.title).toBe('学 API');
    expect(JSON.stringify(parsed.plan)).not.toContain('mock');
  });
});

describe('error mapping', () => {
  it('映射常见错误码到中文', () => {
    expect(messageForErrorCode('UNAUTHENTICATED')).toBe('请先登录');
    expect(messageForErrorCode('CSRF_FAILED')).toContain('安全');
    expect(messageForErrorCode('GOAL_NOT_CONFIRMED')).toContain('确认');
  });

  it('解析错误信封', () => {
    const body = parseErrorBody({
      error: {
        code: 'ROLE_REQUIRED',
        message: 'role needed',
        request_id: 'req_1',
      },
    });
    expect(body?.code).toBe('ROLE_REQUIRED');
  });

  it('错误码映射中文', () => {
    expect(messageForErrorCode('ROLE_REQUIRED')).toBe('请先选择学习角色');
    expect(messageForErrorCode('NO_STRUCTURED_DRAFT')).toContain('结构化');
    expect(messageForErrorCode('CSRF_FAILED')).toContain('安全校验');
    expect(messageForErrorCode('STATE_TRANSITION_DENIED')).toContain(
      '当前状态'
    );
  });
});

describe('classroom schemas', () => {
  it('解析线程快照（含 learning_progress）', () => {
    const parsed = classroomThreadResponseSchema.parse({
      id: 'thr_1',
      goal_id: 'goal_1',
      phase: 'TEACHING',
      intensity: 'hint',
      dial: 0.5,
      script_level: 'L0',
      opening_message: '你好',
      recent_event_ids: ['evt_1'],
      learning_progress: {
        current_node_id: 'sk_1',
        current_node_title: '超时重试',
        phase: 'TEACHING',
        completed_count: 1,
        total_count: 5,
        projection: 'path_index_v1',
      },
    });
    expect(parsed.phase).toBe('TEACHING');
    expect(normalizeIntensity(parsed.intensity)).toBe('hint');
    expect(isPrimaryClassroomPhase(parsed.phase)).toBe(true);
    expect(parsed.learning_progress?.completed_count).toBe(1);
  });

  it('解析 turn 含 context_meta / debug_context', () => {
    const turn = classroomTurnResponseSchema.parse({
      assistant_message: '好的',
      phase: 'CHECKING',
      decision: {
        decision_id: 'dec_1',
        action: 'ask',
        script_level: 'L1',
        intensity: 'hint',
        dial: 0.5,
      },
      request_id: 'req_1',
      turn_id: 'turn_1',
      thread_id: 'thr_1',
      context_meta: {
        context_used: true,
        recent_turns_injected: 2,
        reference_preview: [{ role: 'user', text_preview: '先设超时' }],
      },
      debug_context: null,
    });
    expect(turn.context_meta?.context_used).toBe(true);
    expect(turn.context_meta?.reference_preview).toHaveLength(1);
    expect(turn.debug_context).toBeNull();

    const help = classroomHelpResponseSchema.parse({
      thread_id: 'thr_1',
      intensity: 'explain',
      dial: 0,
      script_level: 'L4',
      phase: 'TEACHING',
      request_id: 'req_2',
    });
    expect(help.intensity).toBe('explain');
    expect(help.help_pending_retest).toBe(true);
  });

  it('解析 history 并映射气泡', () => {
    const history = classroomHistoryResponseSchema.parse({
      thread_id: 'thr_1',
      phase: 'TEACHING',
      current_node_id: 'sk_1',
      events: [
        {
          event_id: 'evt_1',
          seq: 1,
          type: 'user_message',
          occurred_at: '2026-09-17T00:00:00Z',
          data: { text: '你好' },
        },
        {
          event_id: 'evt_2',
          seq: 2,
          type: 'assistant_message',
          occurred_at: '2026-09-17T00:00:01Z',
          data: {
            text: '欢迎',
            context_meta: { context_used: false, reference_preview: [] },
          },
        },
      ],
      has_more: false,
      request_id: 'req_h',
    });
    const msgs = historyEventsToMessages(history.events);
    expect(msgs).toHaveLength(2);
    expect(msgs[0]?.role).toBe('user');
    expect(msgs[1]?.role).toBe('assistant');
  });

  it('解析 SSE envelope', () => {
    const parsed = classroomSseEnvelopeSchema.parse({
      event_id: 'evt_1',
      thread_id: 'thr_1',
      occurred_at: '2026-09-16T00:00:00Z',
      type: 'assistant_message',
      data: { text: 'hello' },
    });
    expect(parsed.type).toBe('assistant_message');
  });
});

describe('practice schemas', () => {
  it('解析练习列表与 run 终态', () => {
    const list = practiceListResponseSchema.parse({
      items: [{ id: 'prc_1', user_id: 'usr_1', title: '练习 A' }],
    });
    expect(list.items[0]?.title).toBe('练习 A');

    const run = practiceRunResponseSchema.parse({
      id: 'srun_1',
      practice_id: 'prc_1',
      status: 'failed',
      request_id: 'req_1',
      verdict: { passed: false, reason_codes: ['TEST_FAILED'] },
      event_type: 'practice.failed_no_mastery',
    });
    expect(isTerminalRunStatus(run.status)).toBe(true);
    expect(run.verdict?.passed).toBe(false);
    expect(run.mastery_updated).toBe(false);
    expect(run.skip_allowed).toBe(false);
  });
});
