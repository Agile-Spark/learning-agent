import { z } from 'zod';

/** ProfileRolePreset */
export const profileRolePresetSchema = z.enum([
  'ai_developer',
  'backend_developer',
  'frontend_developer',
  'custom',
]);

export type ProfileRolePreset = z.infer<typeof profileRolePresetSchema>;

/** N-02 CTA projection — OpenAPI PendingDraftSummary. */
export const pendingDraftSummarySchema = z.object({
  has_structure: z.boolean().optional().default(false),
  notes: z.string().nullable().optional(),
  source_turn_id: z.string().nullable().optional(),
});

export type PendingDraftSummary = z.infer<typeof pendingDraftSummarySchema>;

/** GET /me/profile — ProfileResponse */
export const profileSchema = z.object({
  user_id: z.string(),
  role: z.string().nullable().optional(),
  tech_basics: z.record(z.string(), z.unknown()).default({}),
  preferences: z.record(z.string(), z.unknown()).default({}),
  socratic_dial_base: z.string().nullable().optional(),
  profile_version: z.number().int().default(0),
  profile_json: z.record(z.string(), z.unknown()).default({}),
  pending_draft: pendingDraftSummarySchema.nullable().optional(),
});

export type Profile = z.infer<typeof profileSchema>;

/** Chat turn count for C-t1 (role ∧ ≥1 turn). */
export function profileChatTurnCount(
  profile: Profile | null | undefined
): number {
  const raw = profile?.profile_json?.chat_turn_count;
  return typeof raw === 'number' && Number.isFinite(raw) && raw >= 0
    ? Math.floor(raw)
    : 0;
}

/** C-t1: role saved and at least one profile chat turn. */
export function profileConfirmCtaVisible(
  profile: Profile | null | undefined
): boolean {
  return Boolean(profile?.role) && profileChatTurnCount(profile) >= 1;
}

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
  suggested_profile_updates: z
    .record(z.string(), z.unknown())
    .nullable()
    .optional(),
  pending_draft: pendingDraftSummarySchema.nullable().optional(),
});

export type ProfileChatTurnResponse = z.infer<
  typeof profileChatTurnResponseSchema
>;

/** POST /me/profile/confirm — request (A7 optimistic lock optional). */
export const profileConfirmRequestSchema = z.object({
  expected_profile_version: z
    .number()
    .int()
    .nonnegative()
    .nullable()
    .optional(),
});

export type ProfileConfirmRequest = z.infer<typeof profileConfirmRequestSchema>;

/** POST /me/profile/confirm — response. */
export const profileConfirmResponseSchema = z.object({
  profile: profileSchema,
  confirmed: z.boolean().optional().default(true),
  request_id: z.string(),
});

export type ProfileConfirmResponse = z.infer<
  typeof profileConfirmResponseSchema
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

/** N-02 confirm CTA visual/interaction states (流光 §3). */
export type ProfileConfirmCtaState =
  | 'hidden'
  | 'disabled_no_structure'
  | 'ready'
  | 'saving'
  | 'ready_with_error'
  | 'confirmed';

export function resolveProfileConfirmCtaState(input: {
  profile: Profile | null | undefined;
  busy: boolean;
  saving: boolean;
  confirmedHold: boolean;
  error: string | null;
}): ProfileConfirmCtaState {
  if (input.saving) {
    return 'saving';
  }
  if (input.confirmedHold) {
    return 'confirmed';
  }
  if (!profileConfirmCtaVisible(input.profile)) {
    return 'hidden';
  }
  const hasStructure = Boolean(input.profile?.pending_draft?.has_structure);
  if (!hasStructure) {
    return 'disabled_no_structure';
  }
  if (input.error) {
    return 'ready_with_error';
  }
  if (input.busy) {
    // Keep ready visually but caller disables click while chat/regen/role busy.
    return 'ready';
  }
  return 'ready';
}
