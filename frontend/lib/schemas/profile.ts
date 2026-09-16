import { z } from 'zod';

/** ProfileRolePreset */
export const profileRolePresetSchema = z.enum([
  'ai_developer',
  'backend_developer',
  'frontend_developer',
  'custom',
]);

export type ProfileRolePreset = z.infer<typeof profileRolePresetSchema>;

/** GET /me/profile — ProfileResponse */
export const profileSchema = z.object({
  user_id: z.string(),
  role: z.string().nullable().optional(),
  tech_basics: z.record(z.string(), z.unknown()).default({}),
  preferences: z.record(z.string(), z.unknown()).default({}),
  socratic_dial_base: z.string().nullable().optional(),
  profile_version: z.number().int().default(0),
  profile_json: z.record(z.string(), z.unknown()).default({}),
});

export type Profile = z.infer<typeof profileSchema>;

/** PUT /me/profile/role — ProfileRolePutRequest */
export const profileRolePutSchema = z.object({
  preset: profileRolePresetSchema,
  custom_label: z.string().min(2).max(40).nullable().optional(),
});

export type ProfileRolePut = z.infer<typeof profileRolePutSchema>;

/** POST /me/profile/chat/turns — request */
export const profileChatTurnRequestSchema = z.object({
  message: z.string().min(1).max(4000),
});

export type ProfileChatTurnRequest = z.infer<
  typeof profileChatTurnRequestSchema
>;

const profileChatModelMetaSchema = z.object({
  gateway_role: z.string().default('profile_chat'),
  model_policy_ref: z.string().default('profile_chat_v0_mock'),
  prompt_ref: z.string().default('profile_chat@0.1.0'),
  response_schema: z.string().default('ProfileChatReplyV1'),
});

const profileChatUsageSchema = z.object({
  budget_role: z.string().default('profile_chat'),
  input_tokens: z.number().int().nonnegative().default(0),
  output_tokens: z.number().int().nonnegative().default(0),
});

/** POST /me/profile/chat/turns — ProfileChatTurnResponse */
export const profileChatTurnResponseSchema = z.object({
  user_message: z.string(),
  assistant_message: z.string(),
  profile: profileSchema,
  model: profileChatModelMetaSchema.optional(),
  usage: profileChatUsageSchema.optional(),
});

export type ProfileChatTurnResponse = z.infer<
  typeof profileChatTurnResponseSchema
>;

/** POST /me/profile/regenerate — ProfileRegenerateResponse */
export const profileRegenerateResponseSchema = z.object({
  profile: profileSchema,
  job_id: z.string(),
  status: z.string().default('completed'),
});

export type ProfileRegenerateResponse = z.infer<
  typeof profileRegenerateResponseSchema
>;
