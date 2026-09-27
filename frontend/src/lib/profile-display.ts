import type { ProfileRolePreset } from '@/lib/schemas/profile';
import zh from '@/messages/zh.json';

export const ROLE_PRESETS: ProfileRolePreset[] = [
  'ai_developer',
  'backend_developer',
  'frontend_developer',
  'custom',
];

type RoleMessages = {
  roleEmpty: string;
  roles: Record<string, string>;
};

type SummaryMessages = {
  summaryRole: (label: string) => string;
  summaryRecent: (preview: string) => string;
  summaryTech: (items: string) => string;
  summaryPrefs: (items: string) => string;
};

const defaultRoleMessages: RoleMessages = {
  roleEmpty: zh.me.roleEmpty,
  roles: zh.roles,
};

const defaultSummaryMessages: SummaryMessages = {
  summaryRole: (label) => zh.me.summaryRole.replace('{label}', label),
  summaryRecent: (preview) => zh.me.summaryRecent.replace('{preview}', preview),
  summaryTech: (items) => zh.me.summaryTech.replace('{items}', items),
  summaryPrefs: (items) => zh.me.summaryPrefs.replace('{items}', items),
};

export const MOCK_PROFILE_REGENERATE_MARKER = 'T1.2 mock regenerate';

export function containsMockProfileSummary(value: unknown): boolean {
  return (
    typeof value === 'string' && value.includes(MOCK_PROFILE_REGENERATE_MARKER)
  );
}

export function roleLabel(
  role: string | null | undefined,
  messages: RoleMessages = defaultRoleMessages
): string {
  if (!role) {
    return messages.roleEmpty;
  }
  if (role in messages.roles) {
    return messages.roles[role] ?? role;
  }
  return role;
}

/** Build a short readable summary from profile projection fields. */
export function profileSummaryText(
  profile: {
    role?: string | null;
    tech_basics?: Record<string, unknown>;
    preferences?: Record<string, unknown>;
    profile_json?: Record<string, unknown>;
    profile_version?: number;
  },
  messages: SummaryMessages = defaultSummaryMessages
): string | null {
  const parts: string[] = [];
  const json = profile.profile_json ?? {};
  const summary = typeof json.summary === 'string' ? json.summary : null;
  if (summary && !summary.includes('T1.2 mock regenerate')) {
    parts.push(summary);
  } else if (!summary) {
    const roleLabelText =
      typeof json.role_label === 'string' ? json.role_label : null;
    if (roleLabelText) {
      parts.push(messages.summaryRole(roleLabelText));
    }
    const preview =
      typeof json.last_user_message_preview === 'string'
        ? json.last_user_message_preview
        : null;
    if (preview) {
      parts.push(messages.summaryRecent(preview));
    }
  }
  const stacks = profile.tech_basics?.mentioned_stacks;
  if (Array.isArray(stacks) && stacks.length > 0) {
    parts.push(messages.summaryTech(stacks.slice(0, 4).map(String).join('、')));
  } else {
    const techKeys = Object.keys(profile.tech_basics ?? {}).filter(
      (k) => k !== 'mentioned_stacks'
    );
    if (techKeys.length > 0) {
      parts.push(messages.summaryTech(techKeys.slice(0, 4).join('、')));
    }
  }
  const prefKeys = Object.keys(profile.preferences ?? {});
  if (prefKeys.length > 0) {
    parts.push(messages.summaryPrefs(prefKeys.slice(0, 4).join('、')));
  }
  if (parts.length === 0) {
    return null;
  }
  return parts.join(' · ');
}
