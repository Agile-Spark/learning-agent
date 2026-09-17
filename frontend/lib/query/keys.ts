export const queryKeys = {
  health: ['health', 'live'] as const,
  me: ['me'] as const,
  profile: ['me', 'profile'] as const,
  points: ['me', 'points'] as const,
  goals: ['goals'] as const,
  goal: (goalId: string) => ['goals', goalId] as const,
  diagnostic: (goalId: string) => ['goals', goalId, 'diagnostic'] as const,
  plan: (goalId: string) => ['goals', goalId, 'plan'] as const,
  classroomBootstrap: (goalId: string) =>
    ['classroom', 'bootstrap', goalId] as const,
  classroomThread: (threadId: string) =>
    ['classroom', 'thread', threadId] as const,
};

export const sessionQueryKey = ['me'] as const;
