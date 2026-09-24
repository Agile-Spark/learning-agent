'use client';

import { useEffect, useRef } from 'react';
import { subscribeClassroomV2Events } from '@/lib/api/classroom-v2';
import type { ClassroomSseEnvelope } from '@/lib/schemas/classroom';

const RECONNECT_BASE_MS = 1200;
const RECONNECT_MAX_MS = 12_000;

type Options = {
  threadId: string | null | undefined;
  enabled?: boolean;
  afterSeq?: number | null;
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
  onEvent,
  onConnectionError,
}: Options): void {
  const onEventRef = useRef(onEvent);
  const onErrorRef = useRef(onConnectionError);
  const afterSeqRef = useRef<number | null>(afterSeq);

  useEffect(() => {
    onEventRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    onErrorRef.current = onConnectionError;
  }, [onConnectionError]);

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
        typeof event.seq === 'number' &&
        Number.isFinite(event.seq)
      ) {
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
        await subscribeClassroomV2Events(
          threadId,
          afterSeqRef.current,
          { onEvent: handleEvent },
          abort.signal
        );
        if (!cancelled) {
          scheduleReconnect();
        }
      } catch (error) {
        if (cancelled || abort.signal.aborted) {
          return;
        }
        onErrorRef.current?.(error);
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
  }, [threadId, enabled, afterSeq]);
}
