import { describe, expect, it } from 'vitest';
import {
  isSpecialChar,
  passwordChecks,
  passwordIsValid,
} from '@/lib/auth/password-policy';

describe('password policy', () => {
  it('接受 8–16 位且含大小写和特殊符号', () => {
    expect(passwordIsValid('Abcdefg!')).toBe(true);
    expect(passwordIsValid('Abcd1234!')).toBe(true);
  });

  it('不要求数字，空格不算特殊符号但计入长度', () => {
    expect(passwordIsValid('Abcdefg!')).toBe(true);
    expect(passwordChecks('Abcdef h').special).toBe(false);
    expect(passwordChecks('Abcdef !').special).toBe(true);
    expect(passwordChecks('Abcdef !').length).toBe(true);
  });

  it('拒绝过短、过长、缺大小写或缺特殊符号', () => {
    expect(passwordIsValid('Ab1!')).toBe(false);
    expect(passwordIsValid('Abcdefghijklmnop!')).toBe(false);
    expect(passwordIsValid('abcdefgh!')).toBe(false);
    expect(passwordIsValid('ABCDEFGH!')).toBe(false);
    expect(passwordIsValid('Abcdefgh')).toBe(false);
  });

  it('特殊符号是可见的非字母非数字字符', () => {
    expect(isSpecialChar('!')).toBe(true);
    expect(isSpecialChar(' ')).toBe(false);
    expect(isSpecialChar('A')).toBe(false);
    expect(isSpecialChar('1')).toBe(false);
  });
});
