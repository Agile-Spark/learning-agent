'use client';

import { useCallback } from 'react';
import { useTranslations } from 'next-intl';
import { ApiError } from '@/lib/api/errors';
import { ERROR_CODE_MESSAGE_KEYS } from '@/lib/api/format-error';

/**
 * Resolve API `error.code` to the current locale via next-intl `errors.*`.
 * Falls back to server message / `errors.unknown` for unmapped codes.
 */
export function useApiErrorMessage() {
  const tErrors = useTranslations('errors');

  return useCallback(
    (error: unknown): string => {
      if (error instanceof ApiError) {
        const key = ERROR_CODE_MESSAGE_KEYS[error.code];
        if (key) {
          return tErrors(key as 'validation');
        }
        return error.message || tErrors('unknown');
      }
      if (error instanceof Error) {
        return error.message || tErrors('http');
      }
      return tErrors('http');
    },
    [tErrors]
  );
}
