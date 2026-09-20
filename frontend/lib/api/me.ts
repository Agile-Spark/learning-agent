import { z } from 'zod';
import { apiFetch, type ApiFetchOptions } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import { apiStream, type StreamHandlers } from '@/lib/api/stream';
import { containsMockProfileSummary } from '@/lib/profile-display';
import {
  type BadgesResponse,
  badgesResponseSchema,
} from '@/lib/schemas/badges';
import { type LoginRequest, type Me, meSchema } from '@/lib/schemas/me';
import { type Points, pointsSchema } from '@/lib/schemas/points';
import {
  type Profile,
  type ProfileChatTurnResponse,
  profileChatTurnResponseSchema,
  type ProfileConfirmRequest,
  type ProfileConfirmResponse,
  profileConfirmResponseSchema,
  type ProfileRegenerateResponse,
  profileRegenerateResponseSchema,
  type ProfileRolePut,
  profileSchema,
} from '@/lib/schemas/profile';

const BASE = '/api/backend';

/** Accepts undefined for HTTP 204 No Content. */
const noContentSchema = z.undefined();

export async function getMe(options: ApiFetchOptions = {}): Promise<Me> {
  return apiFetch(`${BASE}/me`, meSchema, options);
}

/**
 * POST /auth/login — CSRF 豁免；成功 200 + MeResponse + 会话 Cookie。
 * 无密码哈希与密码错误都是 401 INVALID_CREDENTIALS。
 */
export async function postLogin(
  body: LoginRequest,
  options: ApiFetchOptions = {}
): Promise<Me> {
  return apiFetch(`${BASE}/auth/login`, meSchema, {
    ...options,
    method: 'POST',
    body,
    skipCsrf: true,
    skipIdempotency: true,
  });
}

export async function getProfile(
  options: ApiFetchOptions = {}
): Promise<Profile> {
  return apiFetch(`${BASE}/me/profile`, profileSchema, options);
}

export async function getPoints(
  options: ApiFetchOptions = {}
): Promise<Points> {
  return apiFetch(`${BASE}/me/points`, pointsSchema, options);
}

export async function getBadges(
  options: ApiFetchOptions = {}
): Promise<BadgesResponse> {
  return apiFetch(`${BASE}/me/badges`, badgesResponseSchema, options);
}

export async function putProfileRole(
  body: ProfileRolePut,
  options: ApiFetchOptions = {}
): Promise<Profile> {
  return apiFetch(`${BASE}/me/profile/role`, profileSchema, {
    ...options,
    method: 'PUT',
    body,
  });
}

export async function postProfileChatTurn(
  message: string,
  options: ApiFetchOptions & StreamHandlers = {}
): Promise<ProfileChatTurnResponse> {
  return apiStream(
    `${BASE}/me/profile/chat/turns`,
    profileChatTurnResponseSchema,
    {
      ...options,
      method: 'POST',
      body: { message },
    }
  );
}

export async function postProfileRegenerate(
  locale: 'zh' | 'en',
  options: ApiFetchOptions & StreamHandlers = {}
): Promise<ProfileRegenerateResponse> {
  const response = await apiStream(
    `${BASE}/me/profile/regenerate`,
    profileRegenerateResponseSchema,
    {
      ...options,
      method: 'POST',
      body: { locale },
    }
  );
  const summary = response.profile.profile_json?.summary;
  if (containsMockProfileSummary(summary)) {
    throw new ApiError('UPSTREAM_MODEL_ERROR', {
      status: 502,
      code: 'UPSTREAM_MODEL_ERROR',
    });
  }
  return response;
}

/** POST /me/profile/confirm — merge pending draft (N-02). */
export async function postProfileConfirm(
  body: ProfileConfirmRequest = {},
  options: ApiFetchOptions = {}
): Promise<ProfileConfirmResponse> {
  return apiFetch(`${BASE}/me/profile/confirm`, profileConfirmResponseSchema, {
    ...options,
    method: 'POST',
    body,
  });
}

export async function postLogout(options: ApiFetchOptions = {}): Promise<void> {
  await apiFetch(`${BASE}/auth/logout`, noContentSchema, {
    ...options,
    method: 'POST',
  });
}
