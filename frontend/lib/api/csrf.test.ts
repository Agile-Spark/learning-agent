import { describe, expect, it } from 'vitest';
import { readCookie } from '@/lib/api/csrf';
import { profileSummaryText, roleLabel } from '@/lib/profile-display';

describe('readCookie (node)', () => {
  it('无 document 时返回 null', () => {
    expect(readCookie('la_csrf')).toBeNull();
  });
});

describe('roleLabel', () => {
  it('映射预置角色', () => {
    expect(roleLabel('ai_developer')).toBe('AI 开发者');
  });

  it('空角色提示', () => {
    expect(roleLabel(null)).toBe('尚未选择角色');
  });
});

describe('profileSummaryText', () => {
  it('无内容时返回 null', () => {
    expect(profileSummaryText({ role: null })).toBeNull();
  });

  it('拼接摘要与技术基础', () => {
    const text = profileSummaryText({
      role: 'ai_developer',
      tech_basics: { mentioned_stacks: ['python', 'langgraph'] },
      profile_json: { summary: '偏好 Agent 方向' },
    });
    expect(text).toContain('偏好 Agent 方向');
    expect(text).toContain('python');
  });
});
