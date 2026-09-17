'use client';

import { useCallback } from 'react';
import { useTranslations } from 'next-intl';
import { profileSummaryText, roleLabel } from '@/lib/profile-display';

export function useRoleLabel() {
  const tMe = useTranslations('me');
  const tRoles = useTranslations('roles');

  return useCallback(
    (role: string | null | undefined) =>
      roleLabel(role, {
        roleEmpty: tMe('roleEmpty'),
        roles: {
          ai_developer: tRoles('ai_developer'),
          backend_developer: tRoles('backend_developer'),
          frontend_developer: tRoles('frontend_developer'),
          custom: tRoles('custom'),
        },
      }),
    [tMe, tRoles]
  );
}

export function useProfileSummaryText() {
  const t = useTranslations('me');

  return useCallback(
    (profile: Parameters<typeof profileSummaryText>[0]): string | null =>
      profileSummaryText(profile, {
        summaryRole: (label) => t('summaryRole', { label }),
        summaryRecent: (preview) => t('summaryRecent', { preview }),
        summaryTech: (items) => t('summaryTech', { items }),
        summaryPrefs: (items) => t('summaryPrefs', { items }),
      }),
    [t]
  );
}
