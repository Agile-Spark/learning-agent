import { z } from 'zod';

/** GET /me/points — PointsResponse（纯展示） */
export const pointsSchema = z.object({
  earned: z.number().int().nonnegative(),
  remaining: z.number().int().nonnegative(),
  currency: z.string().default('points'),
});

export type Points = z.infer<typeof pointsSchema>;
