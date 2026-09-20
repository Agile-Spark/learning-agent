import { type ErrorBody, errorResponseSchema } from '@/lib/schemas/errors';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly details: Record<string, unknown> | undefined;
  readonly body: ErrorBody | null;

  constructor(
    message: string,
    options: {
      status: number;
      code: string;
      requestId?: string | null;
      details?: Record<string, unknown>;
      body?: ErrorBody | null;
    }
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = options.status;
    this.code = options.code;
    this.requestId = options.requestId ?? null;
    this.details = options.details;
    this.body = options.body ?? null;
  }
}

/** Known error codes → i18n key under `errors.*` (messages / copy.errors). */
export const ERROR_CODE_I18N_KEYS: Record<string, string> = {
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

export function parseErrorBody(data: unknown): ErrorBody | null {
  const parsed = errorResponseSchema.safeParse(data);
  if (!parsed.success) {
    return null;
  }
  return parsed.data.error;
}

export async function mapFailedResponse(response: Response): Promise<ApiError> {
  let json: unknown;
  try {
    json = await response.json();
  } catch {
    json = undefined;
  }
  const body = parseErrorBody(json);
  if (body) {
    return new ApiError(body.message, {
      status: response.status,
      code: body.code,
      requestId: body.request_id,
      details: body.details,
      body,
    });
  }
  return new ApiError(`HTTP ${response.status}`, {
    status: response.status,
    code: 'HTTP_ERROR',
    requestId: null,
  });
}
