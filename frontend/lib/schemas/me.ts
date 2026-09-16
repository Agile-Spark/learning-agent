import { z } from 'zod';

/** GET /me — MeResponse */
export const meSchema = z.object({
  user_id: z.string(),
  display_name: z.string().nullable().optional(),
  email: z.string().nullable().optional(),
  workspace_id: z.string(),
});

export type Me = z.infer<typeof meSchema>;

/** POST /auth/dev/login body */
export const devLoginRequestSchema = z.object({
  user_id: z.string().nullable().optional(),
  display_name: z.string().nullable().optional(),
  email: z.string().nullable().optional(),
});

export type DevLoginRequest = z.infer<typeof devLoginRequestSchema>;
