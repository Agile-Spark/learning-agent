export const queryKeys = {
  health: ['health', 'live'] as const,
  me: ['me'] as const,
  profile: ['me', 'profile'] as const,
  points: ['me', 'points'] as const,
  badges: ['me', 'badges'] as const,
  goals: ['goals'] as const,
  goal: (goalId: string) => ['goals', goalId] as const,
  diagnostic: (goalId: string) => ['goals', goalId, 'diagnostic'] as const,
  plan: (goalId: string) => ['goals', goalId, 'plan'] as const,
  project: (goalId: string) => ['goals', goalId, 'project'] as const,
  classroomBootstrap: (goalId: string) =>
    ['classroom', 'bootstrap', goalId] as const,
  classroomThread: (threadId: string) =>
    ['classroom', 'thread', threadId] as const,
  classroomHistory: (threadId: string) =>
    ['classroom', 'history', threadId] as const,
  practices: ['practices'] as const,
  practice: (practiceId: string) => ['practices', practiceId] as const,
  practiceSnapshots: (practiceId: string) =>
    ['practices', practiceId, 'snapshots'] as const,
  practiceRun: (practiceId: string, runId: string) =>
    ['practices', practiceId, 'runs', runId] as const,
};

export const sessionQueryKey = ['me'] as const;
