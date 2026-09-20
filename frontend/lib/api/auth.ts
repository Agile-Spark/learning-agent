import { z } from 'zod';
import { apiFetch, type ApiFetchOptions } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import {
  type EmailCodeRequest,
  type EmailCodeVerifyRequest,
  type Me,
  meSchema,
  type PasswordResetPreview,
  passwordResetPreviewSchema,
  type PasswordResetSubmit,
  type SetupRequest,
} from '@/lib/schemas/me';

const BASE = '/api/backend';

const ackSchema = z.union([z.undefined(), z.null(), z.looseObject({})]);

/** POST /auth/email-codes — same success whether or not the address exists. */
export async function postEmailCode(
  body: EmailCodeRequest,
  options: ApiFetchOptions = {}
): Promise<void> {
  await apiFetch(`${BASE}/auth/email-codes`, ackSchema, {
    ...options,
    method: 'POST',
    body,
    skipCsrf: true,
    skipIdempotency: true,
  });
}

/** POST /auth/email-codes/verify — session on login, or on register of a new address. */
export async function postEmailCodeVerify(
  body: EmailCodeVerifyRequest,
  options: ApiFetchOptions = {}
): Promise<Me> {
  return apiFetch(`${BASE}/auth/email-codes/verify`, meSchema, {
    ...options,
    method: 'POST',
    body,
    skipCsrf: true,
    skipIdempotency: true,
  });
}

/** POST /me/setup — only while setup is incomplete. */
export async function postSetup(
  body: SetupRequest,
  options: ApiFetchOptions = {}
): Promise<Me> {
  return apiFetch(`${BASE}/me/setup`, meSchema, {
    ...options,
    method: 'POST',
    body: {
      display_name: body.display_name,
      password: body.password,
      password_confirm: body.password_confirmation,
      tech_directions: body.tech_directions,
    },
  });
}

/** POST /me/password-reset-requests — mail the signed-in account. CSRF required. */
export async function postPasswordResetRequest(
  options: ApiFetchOptions = {}
): Promise<void> {
  await apiFetch(`${BASE}/me/password-reset-requests`, ackSchema, {
    ...options,
    method: 'POST',
    body: {},
  });
}

/**
 * GET /auth/password-resets/preview — read-only. Does not log in or consume the token.
 * `invalid` is a dead link. `unknown` is a network failure, not a dead link.
 */
export async function getPasswordResetPreview(
  token: string,
  options: ApiFetchOptions = {}
): Promise<'valid' | 'invalid' | 'unknown'> {
  const params = new URLSearchParams({ token });
  try {
    const body: PasswordResetPreview = await apiFetch(
      `${BASE}/auth/password-resets/preview?${params.toString()}`,
      passwordResetPreviewSchema,
      options
    );
    return body.valid === false ? 'invalid' : 'valid';
  } catch (error) {
    if (
      error instanceof ApiError &&
      (error.status === 400 || error.status === 404)
    ) {
      return 'invalid';
    }
    return 'unknown';
  }
}

/** POST /auth/password-resets — updates the token's account and clears this browser session. */
export async function postPasswordReset(
  body: PasswordResetSubmit,
  options: ApiFetchOptions = {}
): Promise<void> {
  await apiFetch(`${BASE}/auth/password-resets`, ackSchema, {
    ...options,
    method: 'POST',
    body: {
      token: body.token,
      password: body.password,
      password_confirm: body.password_confirmation,
    },
    skipCsrf: true,
    skipIdempotency: true,
  });
}
