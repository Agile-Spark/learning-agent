import { z } from 'zod';
import { passwordIsValid, TECH_DIRECTIONS } from '@/lib/auth/password-policy';

export const techDirectionSchema = z.enum(TECH_DIRECTIONS);

export type TechDirection = z.infer<typeof techDirectionSchema>;

/** GET /me — MeResponse. `setup_complete` is absent on APIs that predate MVP-5.5. */
export const meSchema = z.object({
  user_id: z.string(),
  display_name: z.string().nullable().optional(),
  email: z.string().nullable().optional(),
  workspace_id: z.string(),
  setup_complete: z.boolean().optional(),
  tech_directions: z.array(techDirectionSchema).optional(),
});

export type Me = z.infer<typeof meSchema>;

/**
 * Missing `setup_complete` means the account predates this field and can learn.
 * Explicit `false` is an unfinished new account.
 */
export function isSetupComplete(me: { setup_complete?: boolean }): boolean {
  return me.setup_complete !== false;
}

const emailField = z.preprocess(
  (value) => (typeof value === 'string' ? value.trim().toLowerCase() : value),
  z.email()
);

export const emailCodeSceneSchema = z.enum(['login', 'register']);

export type EmailCodeScene = z.infer<typeof emailCodeSceneSchema>;

/** POST /auth/email-codes */
export const emailCodeRequestSchema = z.object({
  email: emailField,
  scene: emailCodeSceneSchema,
});

export type EmailCodeRequest = z.infer<typeof emailCodeRequestSchema>;

/** POST /auth/email-codes/verify — 6-digit code. */
export const emailCodeVerifyRequestSchema = emailCodeRequestSchema.extend({
  code: z.string().regex(/^\d{6}$/),
});

export type EmailCodeVerifyRequest = z.infer<
  typeof emailCodeVerifyRequestSchema
>;

/** POST /me/setup */
export const setupRequestSchema = z
  .object({
    display_name: z.string().trim().min(1).max(128),
    password: z.string().refine((value) => passwordIsValid(value)),
    password_confirmation: z.string(),
    tech_directions: z.array(techDirectionSchema).min(1),
  })
  .refine((value) => value.password === value.password_confirmation);

export type SetupRequest = z.infer<typeof setupRequestSchema>;

/** POST /auth/password-resets */
export const passwordResetSubmitSchema = z
  .object({
    token: z.string().min(1),
    password: z.string().refine((value) => passwordIsValid(value)),
    password_confirmation: z.string(),
  })
  .refine((value) => value.password === value.password_confirmation);

export type PasswordResetSubmit = z.infer<typeof passwordResetSubmitSchema>;

export const passwordResetPreviewSchema = z
  .object({
    valid: z.boolean().optional(),
  })
  .loose();

export type PasswordResetPreview = z.infer<typeof passwordResetPreviewSchema>;

/** POST /auth/login body（OpenAPI LoginRequest） */
export const loginRequestSchema = z.object({
  email: emailField,
  password: z.string().min(1).max(128),
});

export type LoginRequest = z.infer<typeof loginRequestSchema>;
