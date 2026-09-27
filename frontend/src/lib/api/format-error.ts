import { ApiError } from '@/lib/api/errors';
import { messageForErrorCode } from '@/lib/i18n';

const KNOWN_CODES = new Set([
  'VALIDATION_ERROR',
  'UNAUTHENTICATED',
  'FORBIDDEN',
  'CSRF_FAILED',
  'NOT_FOUND',
  'VERSION_CONFLICT',
  'NO_STRUCTURED_DRAFT',
  'STATE_TRANSITION_DENIED',
  'ROLE_REQUIRED',
  'RATE_LIMITED',
  'NOT_IMPLEMENTED',
  'INTERNAL_ERROR',
  'HTTP_ERROR',
  'GOAL_NOT_CONFIRMED',
  'CURRICULUM_SCRIPT_MISSING',
  'RUN_IN_FLIGHT',
  'IDEMPOTENCY_CONFLICT',
  'EMAIL_ALREADY_REGISTERED',
  'INVALID_CREDENTIALS',
  'ACCOUNT_DISABLED',
  'SETUP_REQUIRED',
  'PASSWORD_REUSED',
  'MODEL_CONFIG_MISSING',
  'UPSTREAM_MODEL_ERROR',
  'UPSTREAM_TIMEOUT',
  'SANDBOX_UNAVAILABLE',
  'PLAN_NOT_CONFIRMABLE',
  'PLAN_INCOMPLETE',
  'PLAN_GENERATION_FAILED',
  'REFINE_LIMIT_REACHED',
]);

/** Map API error.code → next-intl `errors.*` key (for useTranslations). */
export const ERROR_CODE_MESSAGE_KEYS: Record<string, string> = {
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

/** Prefer i18n for known codes; otherwise use server message. */
export function userMessageFromApiError(error: unknown): string {
  if (error instanceof ApiError) {
    if (KNOWN_CODES.has(error.code)) {
      return messageForErrorCode(error.code);
    }
    return error.message || messageForErrorCode('unknown');
  }
  if (error instanceof Error) {
    return error.message;
  }
  return messageForErrorCode('HTTP_ERROR');
}
