/**
 * Validate `next` return path for post-login redirect.
 * Only same-origin relative paths; reject protocol-relative and schemes.
 */
export function sanitizeNextPath(
  raw: string | null | undefined,
  fallback = '/'
): string {
  if (!raw) {
    return fallback;
  }
  const trimmed = raw.trim();
  if (!trimmed.startsWith('/') || trimmed.startsWith('//')) {
    return fallback;
  }
  if (
    trimmed.includes('://') ||
    trimmed.toLowerCase().startsWith('javascript:')
  ) {
    return fallback;
  }
  return trimmed;
}
