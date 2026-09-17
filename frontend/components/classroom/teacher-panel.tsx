'use client';

import { copy } from '@/lib/i18n';
import {
  type ClassroomIntensity,
  type ClassroomPhase,
  isPrimaryClassroomPhase,
  normalizeIntensity,
} from '@/lib/schemas/classroom';

type Props = {
  phase: ClassroomPhase;
  intensity: string | null | undefined;
  scriptLevel: string | null | undefined;
  currentNodeId: string | null | undefined;
  helpPendingRetest?: boolean | null;
};

function phaseLabel(phase: ClassroomPhase): string {
  if (isPrimaryClassroomPhase(phase)) {
    return copy.classroom.phase[phase];
  }
  return copy.classroom.phaseOther(phase);
}

function intensityLabel(intensity: ClassroomIntensity | null): string {
  if (!intensity) {
    return copy.classroom.intensityUnknown;
  }
  return copy.classroom.intensity[intensity];
}

export function TeacherPanel({
  phase,
  intensity,
  scriptLevel,
  currentNodeId,
  helpPendingRetest,
}: Props) {
  const normalized = normalizeIntensity(intensity);

  return (
    <aside
      className="flex flex-col gap-4 rounded-3xl bg-white p-6 shadow-sm"
      aria-label={copy.classroom.teacherRegion}
    >
      <div className="flex items-center gap-4">
        <div
          className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-[var(--accent)]/15 text-2xl text-[var(--accent)]"
          aria-hidden
        >
          学
        </div>
        <div>
          <h2 className="text-xl">{copy.classroom.teacherTitle}</h2>
          <p className="mt-1 text-sm text-[var(--muted)]">
            {copy.classroom.teacherHint}
          </p>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div>
          <dt className="text-[var(--muted)]">{copy.classroom.phaseLabel}</dt>
          <dd className="mt-1 font-medium">{phaseLabel(phase)}</dd>
        </div>
        <div>
          <dt className="text-[var(--muted)]">
            {copy.classroom.intensityLabel}
          </dt>
          <dd className="mt-1 font-medium">{intensityLabel(normalized)}</dd>
        </div>
        {scriptLevel ? (
          <div>
            <dt className="text-[var(--muted)]">
              {copy.classroom.scriptLevelLabel}
            </dt>
            <dd className="mt-1 font-medium">{scriptLevel}</dd>
          </div>
        ) : null}
        {currentNodeId ? (
          <div>
            <dt className="text-[var(--muted)]">{copy.classroom.nodeLabel}</dt>
            <dd className="mt-1 truncate font-medium" title={currentNodeId}>
              {currentNodeId}
            </dd>
          </div>
        ) : null}
      </dl>

      {helpPendingRetest ? (
        <p
          className="rounded-2xl bg-[var(--accent)]/10 px-3 py-2 text-sm"
          role="status"
        >
          {copy.classroom.helpPendingHint}
        </p>
      ) : null}
    </aside>
  );
}
