'use client';

import { useEffect, useRef } from 'react';
import { subscribeClassroomEvents } from '@/lib/api/classroom';
import { subscribeClassroomV2Events } from '@/lib/api/classroom-v2';
import type { ClassroomSseEnvelope } from '@/lib/schemas/classroom';

const RECONNECT_BASE_MS = 1200;
const RECONNECT_MAX_MS = 12_000;

type Options = {
  threadId: string | null | undefined;
  enabled?: boolean;
  /**
   * v2 preferred cursor (IMP-5d). When set, uses `/api/v2/.../events?after_seq=`.
   * Disconnect / abort closes stream only — never cancels Run.
   */
  afterSeq?: number | null;
  /** Legacy v1 Last-Event-ID seed (used when afterSeq is null). */
  initialLastEventId?: string | null;
  /** Prefer v2 SSE when afterSeq is a number (including 0). */
  preferV2?: boolean;
  onEvent: (event: ClassroomSseEnvelope) => void;
  onConnectionError?: (error: unknown) => void;
};

/**
 * Classroom SSE subscription via fetch stream + credentials.
 *
 * IMP-5d: aborting this hook only closes the event stream — it must NEVER
 * cancel an active Run. Page leave / SSE drop ≠ cancel.
 */
export function useClassroomSse({
  threadId,
  enabled = true,
  afterSeq = null,
  initialLastEventId = null,
  preferV2 = false,
  onEvent,
  onConnectionError,
}: Options): void {
  const onEventRef = useRef(onEvent);
  const onErrorRef = useRef(onConnectionError);
  const lastEventIdRef = useRef<string | null>(initialLastEventId);
  const afterSeqRef = useRef<number | null>(afterSeq);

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
    afterSeqRef.current = afterSeq ?? null;
  }, [afterSeq, threadId]);

  useEffect(() => {
    if (!enabled || !threadId) {
      return;
    }

    let cancelled = false;
    let attempt = 0;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let activeAbort: AbortController | null = null;
    const useV2 = preferV2 || afterSeq != null;
    // Seed cursor once per connect cycle from props.
    afterSeqRef.current = afterSeq ?? null;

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

    const handleEvent = (event: ClassroomSseEnvelope) => {
      if (
        event.type !== 'snapshot_hint' &&
        !event.event_id.startsWith('hint_')
      ) {
        lastEventIdRef.current = event.event_id;
      }
      if (typeof event.seq === 'number' && Number.isFinite(event.seq)) {
        afterSeqRef.current = event.seq;
      }
      onEventRef.current(event);
    };

    const connect = async () => {
      if (cancelled) {
        return;
      }
      activeAbort?.abort();
      const abort = new AbortController();
      activeAbort = abort;
      try {
        if (useV2) {
          await subscribeClassroomV2Events(
            threadId,
            afterSeqRef.current,
            {
              onEvent: handleEvent,
              onError: (error) => {
                onErrorRef.current?.(error);
              },
            },
            abort.signal
          );
        } else {
          await subscribeClassroomEvents(
            threadId,
            lastEventIdRef.current,
            {
              onEvent: handleEvent,
              onError: (error) => {
                onErrorRef.current?.(error);
              },
            },
            abort.signal
          );
        }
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
      // Close stream only — do not cancel Run (IMP-5d).
      cancelled = true;
      clearReconnect();
      activeAbort?.abort();
    };
    // afterSeq seeds connect via afterSeqRef; omit from deps to avoid reconnect on every seq bump.
  }, [threadId, enabled, preferV2]);
}
