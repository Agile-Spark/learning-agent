import { describe, expect, it } from 'vitest';
import { parseErrorBody } from '@/lib/api/errors';
import { messageForErrorCode } from '@/lib/i18n';
import {
  meSchema,
  pointsSchema,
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

describe('error mapping', () => {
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
  });
});
