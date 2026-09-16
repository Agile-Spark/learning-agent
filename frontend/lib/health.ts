import { z } from 'zod';

export const healthSchema = z.object({
  status: z.literal('ok'),
});

export type HealthResponse = z.infer<typeof healthSchema>;

export async function checkHealth(
  signal?: AbortSignal
): Promise<HealthResponse> {
  const response = await fetch('/api/backend/health/live', {
    signal,
    cache: 'no-store',
  });
  if (!response.ok) {
    throw new Error('health request failed');
  }
  return healthSchema.parse(await response.json());
}
