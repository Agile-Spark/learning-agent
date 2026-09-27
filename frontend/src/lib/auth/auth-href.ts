import { sanitizeNextPath } from '@/lib/auth/safe-next';

/** Build login URL with optional safe `next` return path. */
export function loginHref(returnPath?: string | null): string {
  const next = sanitizeNextPath(returnPath, '');
  if (!next || next === '/') {
    return '/login';
  }
  return `/login?next=${encodeURIComponent(next)}`;
}

/** Build register URL with optional safe `next` return path. */
export function registerHref(returnPath?: string | null): string {
  const next = sanitizeNextPath(returnPath, '');
  if (!next || next === '/') {
    return '/register';
  }
  return `/register?next=${encodeURIComponent(next)}`;
}
