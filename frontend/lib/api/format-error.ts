import { ApiError } from '@/lib/api/errors';
import { messageForErrorCode } from '@/lib/i18n';

const KNOWN_CODES = new Set([
  'VALIDATION_ERROR',
  'UNAUTHENTICATED',
  'FORBIDDEN',
  'CSRF_FAILED',
  'NOT_FOUND',
  'VERSION_CONFLICT',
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
]);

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
