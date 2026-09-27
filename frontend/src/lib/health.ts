import { z } from 'zod';
import { apiFetch } from '@/lib/api/client';

export const healthSchema = z.object({
  status: z.literal('ok'),
});

export type HealthResponse = z.infer<typeof healthSchema>;

export async function checkHealth(
  signal?: AbortSignal
): Promise<HealthResponse> {
  return apiFetch('/api/backend/health/live', healthSchema, {
    signal,
    skipCsrf: true,
    skipIdempotency: true,
  });
}
