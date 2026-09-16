import { copy } from '@/lib/i18n';
import type { ProfileRolePreset } from '@/lib/schemas/profile';

export const ROLE_PRESETS: ProfileRolePreset[] = [
  'ai_developer',
  'backend_developer',
  'frontend_developer',
  'custom',
];

export function roleLabel(role: string | null | undefined): string {
  if (!role) {
    return copy.me.roleEmpty;
  }
  if (role in copy.roles) {
    return copy.roles[role as keyof typeof copy.roles];
  }
  // Custom roles may be stored as free-form label after save.
  return role;
}

/** Build a short readable summary from profile projection fields. */
export function profileSummaryText(profile: {
  role?: string | null;
  tech_basics?: Record<string, unknown>;
  preferences?: Record<string, unknown>;
  profile_json?: Record<string, unknown>;
  profile_version?: number;
}): string | null {
  const parts: string[] = [];
  const json = profile.profile_json ?? {};
  const summary = typeof json.summary === 'string' ? json.summary : null;
  if (summary) {
    parts.push(summary);
  } else {
    const roleLabelText =
      typeof json.role_label === 'string' ? json.role_label : null;
    if (roleLabelText) {
      parts.push(`角色：${roleLabelText}`);
    }
    const preview =
      typeof json.last_user_message_preview === 'string'
        ? json.last_user_message_preview
        : null;
    if (preview) {
      parts.push(`最近补充：${preview}`);
    }
  }
  const stacks = profile.tech_basics?.mentioned_stacks;
  if (Array.isArray(stacks) && stacks.length > 0) {
    parts.push(`技术基础：${stacks.slice(0, 4).map(String).join('、')}`);
  } else {
    const techKeys = Object.keys(profile.tech_basics ?? {}).filter(
      (k) => k !== 'mentioned_stacks'
    );
    if (techKeys.length > 0) {
      parts.push(`技术基础：${techKeys.slice(0, 4).join('、')}`);
    }
  }
  const prefKeys = Object.keys(profile.preferences ?? {});
  if (prefKeys.length > 0) {
    parts.push(`偏好：${prefKeys.slice(0, 4).join('、')}`);
  }
  if (parts.length === 0) {
    return null;
  }
  return parts.join(' · ');
}
