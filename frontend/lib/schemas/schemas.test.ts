import { describe, expect, it } from 'vitest';
import { parseErrorBody } from '@/lib/api/errors';
import { messageForErrorCode } from '@/lib/i18n';
import {
  canEnterClassroom,
  classroomHelpResponseSchema,
  classroomSseEnvelopeSchema,
  classroomThreadResponseSchema,
  classroomTurnResponseSchema,
  goalResponseSchema,
  goalUiPhase,
  isPrimaryClassroomPhase,
  isTerminalRunStatus,
  meSchema,
  normalizeIntensity,
  planPreviewResponseSchema,
  pointsSchema,
  practiceListResponseSchema,
  practiceRunResponseSchema,
  profileChatTurnResponseSchema,
  profileRolePutSchema,
  profileSchema,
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
  it('校验一轮 Chat 响应', () => {
    const parsed = profileChatTurnResponseSchema.parse({
      user_message: '我喜欢 Python',
      assistant_message: '好的，已记下。',
      profile: {
        user_id: 'usr_1',
        role: 'ai_developer',
        profile_version: 1,
      },
    });
    expect(parsed.assistant_message).toContain('记下');
    expect(parsed.profile.role).toBe('ai_developer');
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

  it('goalUiPhase 按状态机映射', () => {
    expect(goalUiPhase('draft')).toBe('clarify');
    expect(goalUiPhase('clarifying')).toBe('clarify');
    expect(goalUiPhase('diagnosing')).toBe('diagnostic');
    expect(goalUiPhase('plan_ready')).toBe('plan');
    expect(goalUiPhase('awaiting_confirmation')).toBe('plan');
    expect(goalUiPhase('active')).toBe('active');
    expect(goalUiPhase('paused')).toBe('other');
  });

  it('仅 active 可进入课堂', () => {
    expect(canEnterClassroom('active')).toBe(true);
    expect(canEnterClassroom('awaiting_confirmation')).toBe(false);
    expect(canEnterClassroom('plan_ready')).toBe(false);
  });

  it('解析计划预览并保留全量节点', () => {
    const parsed = planPreviewResponseSchema.parse({
      goal_id: 'goal_1',
      goal_status: 'awaiting_confirmation',
      plan: {
        course_version_id: 'cv_mock_c1_llm_v0',
        course_slug: 'c1',
        course_title: 'LLM 入门',
        path: {
          node_count: 2,
          nodes: [
            { node_id: 'n1', order: 1, title: '基础' },
            { node_id: 'n2', order: 2, title: '实践' },
          ],
        },
        explanation: '全路径学习',
        disclaimer: '仅供参考',
        diagnostic_advisory: {},
      },
      can_confirm: true,
      request_id: 'req_1',
    });
    expect(parsed.plan.path.nodes).toHaveLength(2);
    expect(parsed.plan.path.nodes.every((n) => n.skipped === false)).toBe(true);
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
    expect(messageForErrorCode('CSRF_FAILED')).toContain('安全校验');
    expect(messageForErrorCode('STATE_TRANSITION_DENIED')).toContain(
      '当前状态'
    );
  });
});

describe('classroom schemas', () => {
  it('解析线程快照', () => {
    const parsed = classroomThreadResponseSchema.parse({
      id: 'thr_1',
      goal_id: 'goal_1',
      phase: 'TEACHING',
      intensity: 'hint',
      dial: 0.5,
      script_level: 'L0',
      opening_message: '你好',
      recent_event_ids: ['evt_1'],
    });
    expect(parsed.phase).toBe('TEACHING');
    expect(normalizeIntensity(parsed.intensity)).toBe('hint');
    expect(isPrimaryClassroomPhase(parsed.phase)).toBe(true);
  });

  it('解析 turn / help 响应', () => {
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
    });
    expect(turn.phase).toBe('CHECKING');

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
