/** MVP-5.5 password rule shared by setup and reset. */

export const TECH_DIRECTIONS = [
  'backend',
  'frontend',
  'ai_application',
] as const;

export type TechDirection = (typeof TECH_DIRECTIONS)[number];

export type PasswordChecks = {
  length: boolean;
  upper: boolean;
  lower: boolean;
  special: boolean;
};

export function passwordCodePoints(password: string): string[] {
  return Array.from(password);
}

/** Visible character that is neither a letter, a number, nor whitespace. */
export function isSpecialChar(ch: string): boolean {
  if (ch.length === 0 || /\s/u.test(ch)) {
    return false;
  }
  if (/\p{C}/u.test(ch)) {
    return false;
  }
  if (/\p{L}/u.test(ch) || /\p{N}/u.test(ch)) {
    return false;
  }
  return true;
}

export function passwordChecks(password: string): PasswordChecks {
  const chars = passwordCodePoints(password);
  return {
    length: chars.length >= 8 && chars.length <= 16,
    upper: chars.some((ch) => /\p{Lu}/u.test(ch)),
    lower: chars.some((ch) => /\p{Ll}/u.test(ch)),
    special: chars.some((ch) => isSpecialChar(ch)),
  };
}

export function passwordIsValid(password: string): boolean {
  const checks = passwordChecks(password);
  return checks.length && checks.upper && checks.lower && checks.special;
}
