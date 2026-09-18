'use client';

import { useEffect, useRef } from 'react';
import { subscribeClassroomEvents } from '@/lib/api/classroom';
import type { ClassroomSseEnvelope } from '@/lib/schemas/classroom';

const RECONNECT_BASE_MS = 1200;
const RECONNECT_MAX_MS = 12_000;

type Options = {
  threadId: string | null | undefined;
  enabled?: boolean;
  /** Seed Last-Event-ID after history hydrate so SSE only receives deltas. */
  initialLastEventId?: string | null;
  /** Called for every parsed SSE envelope (including snapshot_hint). */
  onEvent: (event: ClassroomSseEnvelope) => void;
  onConnectionError?: (error: unknown) => void;
};

/**
 * Classroom SSE subscription via fetch stream + credentials.
 * Resumes with Last-Event-ID query; reconnects with backoff after disconnect.
 * Enable only after N-03 history hydrate completes (not during restoring).
 */
export function useClassroomSse({
  threadId,
  enabled = true,
  initialLastEventId = null,
  onEvent,
  onConnectionError,
}: Options): void {
  const onEventRef = useRef(onEvent);
  const onErrorRef = useRef(onConnectionError);
  const lastEventIdRef = useRef<string | null>(initialLastEventId);

  useEffect(() => {
    onEventRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    onErrorRef.current = onConnectionError;
  }, [onConnectionError]);

  useEffect(() => {
    lastEventIdRef.current = initialLastEventId ?? null;
  }, [initialLastEventId, threadId]);

  useEffect(() => {
    if (!enabled || !threadId) {
      return;
    }

    let cancelled = false;
    let attempt = 0;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let activeAbort: AbortController | null = null;

    const clearReconnect = () => {
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
    };

    const scheduleReconnect = () => {
      if (cancelled) {
        return;
      }
      clearReconnect();
      const delay = Math.min(
        RECONNECT_BASE_MS * 2 ** Math.min(attempt, 4),
        RECONNECT_MAX_MS
      );
      attempt += 1;
      reconnectTimer = setTimeout(() => {
        void connect();
      }, delay);
    };

    const connect = async () => {
      if (cancelled) {
        return;
      }
      activeAbort?.abort();
      const abort = new AbortController();
      activeAbort = abort;
      try {
        await subscribeClassroomEvents(
          threadId,
          lastEventIdRef.current,
          {
            onEvent: (event) => {
              if (
                event.type !== 'snapshot_hint' &&
                !event.event_id.startsWith('hint_')
              ) {
                lastEventIdRef.current = event.event_id;
              }
              onEventRef.current(event);
            },
            onError: (error) => {
              onErrorRef.current?.(error);
            },
          },
          abort.signal
        );
        if (!cancelled) {
          scheduleReconnect();
        }
      } catch {
        if (cancelled || abort.signal.aborted) {
          return;
        }
        scheduleReconnect();
      }
    };

    void connect();

    return () => {
      cancelled = true;
      clearReconnect();
      activeAbort?.abort();
    };
  }, [threadId, enabled, initialLastEventId]);
}
