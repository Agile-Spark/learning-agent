import { z } from 'zod';

/** Machine-readable error codes (OpenAPI ErrorCode). */
export const errorCodeSchema = z.enum([
  'VALIDATION_ERROR',
  'UNAUTHENTICATED',
  'FORBIDDEN',
  'CSRF_FAILED',
  'NOT_FOUND',
  'VERSION_CONFLICT',
  'NO_STRUCTURED_DRAFT',
  'IDEMPOTENCY_CONFLICT',
  'STATE_TRANSITION_DENIED',
  'ROLE_REQUIRED',
  'RATE_LIMITED',
  'UPSTREAM_MODEL_ERROR',
  'SANDBOX_UNAVAILABLE',
  'UPSTREAM_TIMEOUT',
  'GOAL_NOT_CONFIRMED',
  'COURSE_VERSION_FROZEN',
  'MASTERY_LOW_CONFIDENCE',
  'QUOTA_EXCEEDED',
  'DELETION_IN_PROGRESS',
  'NOT_IMPLEMENTED',
  'INTERNAL_ERROR',
  'HTTP_ERROR',
]);

export type ErrorCode = z.infer<typeof errorCodeSchema>;

export const errorBodySchema = z.object({
  code: z.string(),
  message: z.string(),
  request_id: z.string(),
  details: z.record(z.string(), z.unknown()).optional(),
});

export const errorResponseSchema = z.object({
  error: errorBodySchema,
});

export type ErrorBody = z.infer<typeof errorBodySchema>;
export type ErrorResponse = z.infer<typeof errorResponseSchema>;
