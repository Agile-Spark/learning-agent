'use client';

import { useEffect, useState } from 'react';
import {
  learningAgentDevtools,
  type LearningAgentEventMap,
} from '@/lib/devtools/event-client';

type SessionState = LearningAgentEventMap['session-state'];
type ProfileState = LearningAgentEventMap['profile-state'];
type RuntimeAction = LearningAgentEventMap['runtime-action'] & {
  id: string;
};

const emptySession: SessionState = {
  authenticated: false,
  userId: null,
  displayName: null,
};

const emptyProfile: ProfileState = {
  role: null,
  profileVersion: null,
};

export function LearningAgentDevtoolsPanel() {
  const [session, setSession] = useState<SessionState>(emptySession);
  const [profile, setProfile] = useState<ProfileState>(emptyProfile);
  const [actions, setActions] = useState<RuntimeAction[]>([]);

  useEffect(() => {
    const offSession = learningAgentDevtools.on('session-state', (event) => {
      setSession(event.payload);
    });
    const offProfile = learningAgentDevtools.on('profile-state', (event) => {
      setProfile(event.payload);
    });
    const offAction = learningAgentDevtools.on('runtime-action', (event) => {
      const id = crypto.randomUUID();
      setActions((prev) => {
        // Dev Strict Mode can apply this updater twice. Reuse the same id so
        // the second pass does not insert a duplicate row.
        if (prev.some((item) => item.id === id)) {
          return prev;
        }
        return [{ ...event.payload, id }, ...prev].slice(0, 20);
      });
    });
    return () => {
      offSession();
      offProfile();
      offAction();
    };
  }, []);

  return (
    <div
      style={{
        padding: 12,
        fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
        fontSize: 12,
        lineHeight: 1.45,
        color: 'inherit',
      }}
    >
      <section style={{ marginBottom: 16 }}>
        <h3 style={{ margin: '0 0 8px', fontSize: 13 }}>Session</h3>
        <pre style={{ margin: 0, whiteSpace: 'pre-wrap' }}>
          {JSON.stringify(session, null, 2)}
        </pre>
      </section>
      <section style={{ marginBottom: 16 }}>
        <h3 style={{ margin: '0 0 8px', fontSize: 13 }}>Profile</h3>
        <pre style={{ margin: 0, whiteSpace: 'pre-wrap' }}>
          {JSON.stringify(profile, null, 2)}
        </pre>
      </section>
      <section>
        <h3 style={{ margin: '0 0 8px', fontSize: 13 }}>Recent actions</h3>
        {actions.length === 0 ? (
          <p style={{ margin: 0, opacity: 0.7 }}>No actions yet.</p>
        ) : (
          <ul style={{ margin: 0, paddingLeft: 16 }}>
            {actions.map((item) => (
              <li key={item.id}>
                {item.at} — {item.action}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
