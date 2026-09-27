/** Cookie name for Double Submit CSRF (readable; matches backend csrf_cookie_name). */
export const CSRF_COOKIE_NAME = 'la_csrf';

/** Header name expected by backend CSRF validation. */
export const CSRF_HEADER = 'X-CSRF-Token';

/**
 * Read a cookie value from `document.cookie` (browser only).
 * Returns null when missing or when not in a browser environment.
 */
export function readCookie(name: string): string | null {
  if (typeof document === 'undefined') {
    return null;
  }
  const prefix = `${encodeURIComponent(name)}=`;
  const parts = document.cookie.split(';');
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
    // Also match unencoded name (cookies are usually plain ASCII).
    const plain = `${name}=`;
    if (trimmed.startsWith(plain)) {
      return decodeURIComponent(trimmed.slice(plain.length));
    }
  }
  return null;
}

export function readCsrfToken(): string | null {
  return readCookie(CSRF_COOKIE_NAME);
}
