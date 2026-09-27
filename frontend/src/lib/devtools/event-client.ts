import { EventClient } from '@tanstack/devtools-event-client';

export type LearningAgentEventMap = {
  'session-state': {
    authenticated: boolean;
    userId: string | null;
    displayName: string | null;
  };
  'profile-state': {
    role: string | null;
    profileVersion: number | null;
  };
  'runtime-action': {
    action:
      | 'login'
      | 'register'
      | 'logout'
      | 'profile-role'
      | 'profile-chat'
      | 'profile-regenerate'
      | 'profile-confirm'
      | 'goal-create'
      | 'goal-clarify'
      | 'goal-diagnostic-answer'
      | 'goal-diagnostic-finish'
      | 'goal-plan-confirm'
      | 'goal-plan-update'
      | 'goal-plan-refine'
      | 'goal-plan-abandon'
      | 'goal-plan-retry'
      | 'classroom-bootstrap'
      | 'classroom-turn'
      | 'classroom-help'
      | 'practice-create'
      | 'practice-save-code'
      | 'practice-run'
      | 'project-stage-submit';
    at: string;
  };
};

class LearningAgentEventClient extends EventClient<LearningAgentEventMap> {
  constructor() {
    super({
      pluginId: 'learning-agent',
    });
  }
}

/** Shared typed bus for LearningAgent runtime inspection in Devtools. */
export const learningAgentDevtools = new LearningAgentEventClient();
