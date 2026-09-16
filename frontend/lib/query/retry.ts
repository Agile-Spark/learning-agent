import { ApiError } from '@/lib/api/errors';

export function isUnauthenticated(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

export function shouldRetryQuery(
  failureCount: number,
  error: unknown
): boolean {
  if (
    error instanceof ApiError &&
    (error.status === 401 || error.status === 403)
  ) {
    return false;
  }
  return failureCount < 2;
}
