import { z } from 'zod';
import { apiFetch, type ApiFetchOptions } from '@/lib/api/client';
import {
  type BadgesResponse,
  badgesResponseSchema,
} from '@/lib/schemas/badges';
import { type DevLoginRequest, type Me, meSchema } from '@/lib/schemas/me';
import { type Points, pointsSchema } from '@/lib/schemas/points';
import {
  type Profile,
  type ProfileChatTurnResponse,
  profileChatTurnResponseSchema,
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
  options: ApiFetchOptions = {}
): Promise<ProfileChatTurnResponse> {
  return apiFetch(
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
  options: ApiFetchOptions = {}
): Promise<ProfileRegenerateResponse> {
  return apiFetch(
    `${BASE}/me/profile/regenerate`,
    profileRegenerateResponseSchema,
    {
      ...options,
      method: 'POST',
    }
  );
}

export async function postDevLogin(
  body: DevLoginRequest = {},
  options: ApiFetchOptions = {}
): Promise<Me> {
  return apiFetch(`${BASE}/auth/dev/login`, meSchema, {
    ...options,
    method: 'POST',
    body,
    skipCsrf: true,
  });
}

export async function postLogout(options: ApiFetchOptions = {}): Promise<void> {
  await apiFetch(`${BASE}/auth/logout`, noContentSchema, {
    ...options,
    method: 'POST',
  });
}
