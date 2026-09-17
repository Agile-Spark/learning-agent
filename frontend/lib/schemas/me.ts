import { z } from 'zod';

/** GET /me — MeResponse */
export const meSchema = z.object({
  user_id: z.string(),
  display_name: z.string().nullable().optional(),
  email: z.string().nullable().optional(),
  workspace_id: z.string(),
});

export type Me = z.infer<typeof meSchema>;

const emailField = z.preprocess(
  (value) => (typeof value === 'string' ? value.trim().toLowerCase() : value),
  z.email()
);

/** POST /auth/register body（OpenAPI RegisterRequest） */
export const registerRequestSchema = z.object({
  email: emailField,
  password: z.string().min(8).max(128),
  display_name: z.string().trim().min(1).max(128).optional(),
});

export type RegisterRequest = z.infer<typeof registerRequestSchema>;

/** POST /auth/login body（OpenAPI LoginRequest） */
export const loginRequestSchema = z.object({
  email: emailField,
  password: z.string().min(1).max(128),
});

export type LoginRequest = z.infer<typeof loginRequestSchema>;
