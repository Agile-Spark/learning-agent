import { z } from 'zod';

/** OpenAPI BadgeEarnedItem.kind — stage/course completion only (never mastery/skip). */
export const badgeKindSchema = z.enum(['stage_completed', 'course_completed']);

export type BadgeKind = z.infer<typeof badgeKindSchema>;

export const badgeEarnedItemSchema = z.object({
  id: z.string(),
  badge_code: z.string(),
  title: z.string(),
  description: z.string().optional().default(''),
  kind: z.string(),
  earned_at: z.string(),
  goal_id: z.string().nullable().optional(),
  stage_id: z.string().nullable().optional(),
  course_version_id: z.string().nullable().optional(),
  theme: z.string().nullable().optional(),
  source_event_id: z.string().nullable().optional(),
});

export type BadgeEarnedItem = z.infer<typeof badgeEarnedItemSchema>;

export const badgeCatalogItemSchema = z.object({
  badge_code: z.string(),
  title: z.string(),
  description: z.string(),
  kind: z.string(),
  unlock_hint: z.string(),
  unlocked: z.boolean().optional().default(false),
});

export type BadgeCatalogItem = z.infer<typeof badgeCatalogItemSchema>;

export const badgesResponseSchema = z.object({
  earned: z.array(badgeEarnedItemSchema),
  catalog: z.array(badgeCatalogItemSchema),
});

export type BadgesResponse = z.infer<typeof badgesResponseSchema>;

/** Pending unlock = catalog rows not yet unlocked. */
export function pendingCatalogItems(
  catalog: BadgeCatalogItem[]
): BadgeCatalogItem[] {
  return catalog.filter((item) => !item.unlocked);
}
