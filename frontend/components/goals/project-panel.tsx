'use client';

import { useMemo, useState } from 'react';
import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import {
  useProjectQuery,
  useSubmitProjectStageMutation,
} from '@/lib/query/hooks';
import {
  firstAvailableStage,
  type ProjectStageItem,
} from '@/lib/schemas/project';

function stageStatusLabel(status: string): string {
  return copy.goals.projectStageStatus[status] ?? status;
}

function projectStatusLabel(status: string): string {
  return copy.goals.projectStatus[status] ?? status;
}

function checklistLabel(key: string): string {
  return copy.goals.checklistLabels[key] ?? key;
}

function initialChecklist(stage: ProjectStageItem): Record<string, boolean> {
  const next: Record<string, boolean> = {};
  for (const key of stage.required_checklist) {
    next[key] = stage.checklist[key] ?? false;
  }
  return next;
}

type StageSubmitFormProps = {
  stage: ProjectStageItem;
  submitting: boolean;
  onSubmit: (input: {
    artifact_refs: string[];
    checklist: Record<string, boolean>;
    summary: string | null;
  }) => void;
};

function StageSubmitForm({
  stage,
  submitting,
  onSubmit,
}: StageSubmitFormProps) {
  const [artifactInput, setArtifactInput] = useState(
    stage.artifact_refs.length > 0
      ? stage.artifact_refs.join('\n')
      : 'placeholder://repo/README.md'
  );
  const [summary, setSummary] = useState(stage.summary ?? '');
  const [checklist, setChecklist] = useState(() => initialChecklist(stage));
  const [localError, setLocalError] = useState<string | null>(null);

  const onToggleCheck = (key: string) => {
    setChecklist((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleSubmit = () => {
    const refs = artifactInput
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    if (refs.length < (stage.min_artifact_refs ?? 1)) {
      setLocalError(copy.goals.projectNeedArtifact);
      return;
    }
    for (const key of stage.required_checklist) {
      if (!checklist[key]) {
        setLocalError(copy.goals.projectNeedChecklist);
        return;
      }
    }
    const minSummary = stage.min_summary_chars ?? 0;
    if (minSummary > 0 && summary.trim().length < minSummary) {
      setLocalError(copy.goals.projectNeedSummary(minSummary));
      return;
    }
    setLocalError(null);
    onSubmit({
      artifact_refs: refs,
      checklist,
      summary: summary.trim() ? summary.trim() : null,
    });
  };

  return (
    <section className="mt-6" aria-labelledby="project-submit-heading">
      <h3 id="project-submit-heading" className="text-base font-medium">
        {stage.title} · {copy.goals.projectSubmit}
      </h3>

      <label className="mt-4 block text-sm">
        <span className="text-[var(--muted)]">
          {copy.goals.projectArtifactLabel}
        </span>
        <textarea
          className="mt-2 w-full rounded-2xl border border-black/12 bg-white px-4 py-3 font-mono text-sm"
          rows={2}
          value={artifactInput}
          onChange={(e) => setArtifactInput(e.target.value)}
          placeholder={copy.goals.projectArtifactPlaceholder}
        />
      </label>

      <fieldset className="mt-4">
        <legend className="text-sm text-[var(--muted)]">
          {copy.goals.projectChecklist}
        </legend>
        <ul className="mt-2 grid gap-2">
          {stage.required_checklist.map((key) => (
            <li key={key}>
              <label className="flex items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  className="size-4"
                  checked={Boolean(checklist[key])}
                  onChange={() => onToggleCheck(key)}
                />
                {checklistLabel(key)}
              </label>
            </li>
          ))}
        </ul>
      </fieldset>

      {(stage.min_summary_chars ?? 0) > 0 ? (
        <label className="mt-4 block text-sm">
          <span className="text-[var(--muted)]">
            {copy.goals.projectSummaryLabel}
          </span>
          <textarea
            className="mt-2 w-full rounded-2xl border border-black/12 bg-white px-4 py-3 text-sm"
            rows={3}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder={copy.goals.projectSummaryPlaceholder}
          />
        </label>
      ) : null}

      <button
        type="button"
        className="mt-5 rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
        onClick={handleSubmit}
        disabled={submitting}
      >
        {submitting ? copy.goals.projectSubmitting : copy.goals.projectSubmit}
      </button>

      {localError ? (
        <p className="mt-3 text-sm text-red-800" role="alert">
          {localError}
        </p>
      ) : null}
    </section>
  );
}

type Props = {
  goalId: string;
  enabled: boolean;
};

export function ProjectPanel({ goalId, enabled }: Props) {
  const projectQuery = useProjectQuery(goalId, enabled);
  const submitMutation = useSubmitProjectStageMutation(goalId);
  const [feedback, setFeedback] = useState<string | null>(null);

  const available = useMemo(() => {
    if (!projectQuery.data) {
      return null;
    }
    return firstAvailableStage(projectQuery.data.stages);
  }, [projectQuery.data]);

  if (!enabled) {
    return null;
  }

  if (projectQuery.isPending) {
    return (
      <div
        className="mt-6 rounded-3xl bg-white p-6 shadow-sm"
        aria-busy="true"
        role="status"
      >
        <h2 className="text-2xl">{copy.goals.projectTitle}</h2>
        <p className="mt-3 text-[var(--muted)]">{copy.goals.projectLoading}</p>
      </div>
    );
  }

  if (projectQuery.isError) {
    return (
      <div className="mt-6 rounded-3xl bg-white p-6 shadow-sm" role="alert">
        <h2 className="text-2xl">{copy.goals.projectTitle}</h2>
        <p className="mt-3 text-red-800">
          {userMessageFromApiError(projectQuery.error) ||
            copy.goals.projectLoadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-4 py-2"
          onClick={() => {
            void projectQuery.refetch();
          }}
        >
          {copy.goals.retry}
        </button>
      </div>
    );
  }

  const project = projectQuery.data;
  if (!project) {
    return null;
  }

  return (
    <div className="mt-6 rounded-3xl bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl">{copy.goals.projectTitle}</h2>
          <p className="mt-1 text-lg">{project.title}</p>
        </div>
        <span className="rounded-full bg-[var(--bg)] px-3 py-1 text-sm text-[var(--muted)]">
          {projectStatusLabel(project.status)}
        </span>
      </div>
      <p className="mt-3 text-[var(--muted)]">{project.completion_project}</p>
      <p className="mt-2 text-sm text-[var(--muted)]">
        {copy.goals.projectHint}
      </p>
      <p className="mt-3 text-sm">
        {copy.goals.projectProgress(
          project.progress.stages_completed,
          project.progress.stages_total,
          project.progress.percent
        )}
      </p>

      <section className="mt-6" aria-labelledby="project-stages-heading">
        <h3 id="project-stages-heading" className="text-base font-medium">
          {copy.goals.projectStages}
        </h3>
        <ol className="mt-3 grid gap-3">
          {project.stages.map((stage) => (
            <li
              key={stage.id}
              className="rounded-2xl border border-black/8 px-4 py-3"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="font-medium">
                  {stage.order}. {stage.title}
                </p>
                <span className="text-xs text-[var(--muted)]">
                  {stageStatusLabel(stage.status)}
                </span>
              </div>
              {stage.description ? (
                <p className="mt-1 text-sm text-[var(--muted)]">
                  {stage.description}
                </p>
              ) : null}
            </li>
          ))}
        </ol>
      </section>

      {project.status === 'completed' ? (
        <p className="mt-6 text-[var(--accent)]" role="status">
          {copy.goals.projectCompleted}
        </p>
      ) : available ? (
        <StageSubmitForm
          key={available.id}
          stage={available}
          submitting={submitMutation.isPending}
          onSubmit={(body) => {
            setFeedback(null);
            submitMutation.mutate(
              {
                stageId: available.id,
                body: { ...body, use_fake_judge: false },
              },
              {
                onSuccess: (res) => {
                  if (res.acceptance.passed) {
                    const badgeNote =
                      res.badges_awarded.length > 0
                        ? ` · ${copy.goals.projectBadgesAwarded}：${res.badges_awarded
                            .map((b) => b.title)
                            .join('、')}`
                        : '';
                    setFeedback(`${copy.goals.projectSubmitOk}${badgeNote}`);
                  } else {
                    const codes = res.acceptance.reason_codes?.join(', ') || '';
                    setFeedback(
                      codes
                        ? `${copy.goals.projectSubmitFail}（${codes}）`
                        : copy.goals.projectSubmitFail
                    );
                  }
                },
                onError: (err) => {
                  setFeedback(userMessageFromApiError(err));
                },
              }
            );
          }}
        />
      ) : (
        <p className="mt-6 text-[var(--muted)]">
          {copy.goals.projectNoAvailable}
        </p>
      )}

      {feedback ? (
        <p className="mt-4 text-sm text-[var(--muted)]" role="status">
          {feedback}
        </p>
      ) : null}
    </div>
  );
}
