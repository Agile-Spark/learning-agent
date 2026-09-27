'use client';

import { useEffect, useMemo, useState, useSyncExternalStore } from 'react';
import { type ReplyDraft, splitGraphemes } from '@/lib/classroom/reply-draft';

const CHARACTER_INTERVAL_MS = 22;
const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)';

function subscribeReducedMotion(onChange: () => void): () => void {
  const media = window.matchMedia?.(REDUCED_MOTION_QUERY);
  media?.addEventListener('change', onChange);
  return () => media?.removeEventListener('change', onChange);
}

function getReducedMotion(): boolean {
  return window.matchMedia?.(REDUCED_MOTION_QUERY).matches ?? false;
}

export function AnimatedReply({
  draft,
  onFinished,
}: {
  draft: ReplyDraft;
  onFinished: (runId: string, messageId: string) => void;
}) {
  const [visibleCount, setVisibleCount] = useState(0);
  const reducedMotion = useSyncExternalStore(
    subscribeReducedMotion,
    getReducedMotion,
    () => false
  );
  const characters = useMemo(() => splitGraphemes(draft.text), [draft.text]);
  const displayedCount = reducedMotion ? characters.length : visibleCount;

  useEffect(() => {
    if (reducedMotion || visibleCount >= characters.length) {
      return;
    }
    const timer = window.setInterval(() => {
      setVisibleCount((current) => Math.min(current + 1, characters.length));
    }, CHARACTER_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [characters.length, reducedMotion, visibleCount]);

  useEffect(() => {
    if (
      draft.completed &&
      !draft.revealed &&
      displayedCount >= characters.length
    ) {
      onFinished(draft.runId, draft.messageId);
    }
  }, [
    characters.length,
    draft.completed,
    draft.revealed,
    draft.messageId,
    draft.runId,
    displayedCount,
    onFinished,
  ]);

  const animating = !draft.completed || displayedCount < characters.length;

  return (
    <p className="text-base leading-normal whitespace-pre-wrap text-foreground">
      {characters.slice(0, displayedCount).join('')}
      {animating ? (
        <span
          className="inline-block h-4 w-0.5 bg-foreground"
          aria-hidden="true"
        />
      ) : null}
    </p>
  );
}
