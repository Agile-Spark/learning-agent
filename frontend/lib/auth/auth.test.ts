import { describe, expect, it } from 'vitest';
import { ERROR_CODE_MESSAGE_KEYS } from '@/lib/api/format-error';
import { loginHref, registerHref } from '@/lib/auth/auth-href';
import { sanitizeNextPath } from '@/lib/auth/safe-next';
import { messageForErrorCode } from '@/lib/i18n';
import { loginRequestSchema, setupRequestSchema } from '@/lib/schemas/me';

describe('sanitizeNextPath', () => {
  it('允许站内相对路径', () => {
    expect(sanitizeNextPath('/goals/g1')).toBe('/goals/g1');
  });

  it('拒绝协议相对与外链', () => {
    expect(sanitizeNextPath('//evil.com')).toBe('/');
    expect(sanitizeNextPath('https://evil.com')).toBe('/');
    expect(sanitizeNextPath('javascript:alert(1)')).toBe('/');
  });
});

describe('auth href helpers', () => {
  it('默认登录/注册无 next', () => {
    expect(loginHref('/')).toBe('/login');
    expect(registerHref(null)).toBe('/register');
  });

  it('附带编码后的 next', () => {
    expect(loginHref('/goals/1')).toBe('/login?next=%2Fgoals%2F1');
  });
});

describe('auth request schemas', () => {
  const validSetup = {
    display_name: 'Ada',
    password: 'Abcdefg!',
    password_confirmation: 'Abcdefg!',
    tech_directions: ['backend'] as const,
  };

  it('接受完成设置的合法请求', () => {
    expect(setupRequestSchema.parse(validSetup).tech_directions).toEqual([
      'backend',
    ]);
  });

  it('拒绝过弱密码与空方向', () => {
    expect(() =>
      setupRequestSchema.parse({
        ...validSetup,
        password: 'short',
        password_confirmation: 'short',
      })
    ).toThrow();
    expect(() =>
      setupRequestSchema.parse({ ...validSetup, tech_directions: [] })
    ).toThrow();
  });

  it('login schema 接受非空密码', () => {
    expect(
      loginRequestSchema.parse({ email: 'a@b.com', password: 'x' }).email
    ).toBe('a@b.com');
  });

  it('display_name 最长 128', () => {
    expect(() =>
      setupRequestSchema.parse({
        ...validSetup,
        display_name: 'x'.repeat(129),
      })
    ).toThrow();
  });
});

describe('auth / LLM error code i18n keys', () => {
  it('映射 EMAIL_ALREADY_REGISTERED / INVALID_CREDENTIALS / MODEL_CONFIG_MISSING', () => {
    expect(ERROR_CODE_MESSAGE_KEYS.EMAIL_ALREADY_REGISTERED).toBe(
      'emailAlreadyRegistered'
    );
    expect(ERROR_CODE_MESSAGE_KEYS.INVALID_CREDENTIALS).toBe(
      'invalidCredentials'
    );
    expect(ERROR_CODE_MESSAGE_KEYS.MODEL_CONFIG_MISSING).toBe(
      'modelConfigMissing'
    );
    expect(messageForErrorCode('MODEL_CONFIG_MISSING')).toContain('未配置');
    expect(messageForErrorCode('INVALID_CREDENTIALS')).toContain('不正确');
    expect(messageForErrorCode('ACCOUNT_DISABLED')).toContain('停用');
    expect(messageForErrorCode('EMAIL_ALREADY_REGISTERED')).toContain('已注册');
  });
});
