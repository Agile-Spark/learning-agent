/**
 * Legacy zh-only bridge for non-React callers (unit tests, format-error fallback).
 * User-visible UI must use next-intl `messages/{locale}.json` + `useTranslations`.
 */
import zh from '@/messages/zh.json';

export const copy = {
  brand: zh.brand,
  subtitle: zh.subtitle,
  nav: zh.nav,
  unavailable: zh.unavailable,
  empty: zh.empty,
  me: zh.me,
  roles: zh.roles,
  profileSetup: zh.profileSetup,
  goals: zh.goals,
  classroom: zh.classroom,
  practices: zh.practices,
  playground: zh.playground,
  errors: zh.errors,
  health: zh.health,
} as const;

export type Copy = typeof copy;

/** Prefer ERROR_CODE_MESSAGE_KEYS from `@/lib/api/format-error` in UI code. */
export const ERROR_CODE_MAP: Record<string, keyof typeof zh.errors> = {
  VALIDATION_ERROR: 'validation',
  UNAUTHENTICATED: 'unauthenticated',
  FORBIDDEN: 'forbidden',
  CSRF_FAILED: 'csrf',
  NOT_FOUND: 'notFound',
  VERSION_CONFLICT: 'versionConflict',
  NO_STRUCTURED_DRAFT: 'noStructuredDraft',
  STATE_TRANSITION_DENIED: 'stateTransitionDenied',
  ROLE_REQUIRED: 'roleRequired',
  RATE_LIMITED: 'rateLimited',
  NOT_IMPLEMENTED: 'notImplemented',
  INTERNAL_ERROR: 'internal',
  HTTP_ERROR: 'http',
  GOAL_NOT_CONFIRMED: 'goalNotConfirmed',
  CURRICULUM_SCRIPT_MISSING: 'curriculumMissing',
  RUN_IN_FLIGHT: 'runInFlight',
  IDEMPOTENCY_CONFLICT: 'idempotencyConflict',
  EMAIL_ALREADY_REGISTERED: 'emailAlreadyRegistered',
  INVALID_CREDENTIALS: 'invalidCredentials',
  ACCOUNT_DISABLED: 'accountDisabled',
  SETUP_REQUIRED: 'setupRequired',
  PASSWORD_REUSED: 'passwordReused',
  MODEL_CONFIG_MISSING: 'modelConfigMissing',
  UPSTREAM_MODEL_ERROR: 'upstreamModelError',
  UPSTREAM_TIMEOUT: 'upstreamTimeout',
  SANDBOX_UNAVAILABLE: 'sandboxUnavailable',
  PLAN_NOT_CONFIRMABLE: 'planNotConfirmable',
  PLAN_INCOMPLETE: 'planIncomplete',
  PLAN_GENERATION_FAILED: 'planGenerationFailed',
  REFINE_LIMIT_REACHED: 'refineLimitReached',
};

/** Map API error.code → zh fallback (non-React). Prefer `useApiErrorMessage` in UI. */
export function messageForErrorCode(code: string): string {
  const key = ERROR_CODE_MAP[code];
  return key ? zh.errors[key] : zh.errors.unknown;
}
