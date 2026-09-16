export const queryKeys = {
  health: ['health', 'live'] as const,
  me: ['me'] as const,
  profile: ['me', 'profile'] as const,
  points: ['me', 'points'] as const,
};

export const sessionQueryKey = ['me'] as const;
