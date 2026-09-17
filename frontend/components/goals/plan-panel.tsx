'use client';

import { useState } from 'react';
import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import {
  useConfirmPlanMutation,
  usePlanQuery,
  useRevisePlanMutation,
} from '@/lib/query/hooks';
import type { PlanDocument } from '@/lib/schemas/goals';

type Props = {
  goalId: string;
  enabled: boolean;
  onConfirmed: () => void;
};

export function PlanPanel({ goalId, enabled, onConfirmed }: Props) {
  const planQuery = usePlanQuery(goalId, enabled);
  const confirmMutation = useConfirmPlanMutation(goalId);
  const reviseMutation = useRevisePlanMutation(goalId);
  const [error, setError] = useState<string | null>(null);

  const plan = planQuery.data?.plan;
  const canConfirm = planQuery.data?.can_confirm ?? false;
  const busy = confirmMutation.isPending || reviseMutation.isPending;

  const onConfirm = () => {
    if (!plan?.course_version_id) {
      return;
    }
    setError(null);
    confirmMutation.mutate(
      { course_version_id: plan.course_version_id },
      {
        onSuccess: () => {
          onConfirmed();
        },
        onError: (err) => {
          setError(userMessageFromApiError(err));
        },
      }
    );
  };

  const onRevise = () => {
    setError(null);
    reviseMutation.mutate(
      {},
      {
        onSuccess: () => {
          void planQuery.refetch();
        },
        onError: (err) => {
          setError(userMessageFromApiError(err));
        },
      }
    );
  };

  if (planQuery.isPending) {
    return (
      <div className="rounded-3xl bg-white p-6 shadow-sm" aria-busy="true">
        <h2 className="text-2xl">{copy.goals.planTitle}</h2>
        <p className="mt-3 text-[var(--muted)]">{copy.goals.planLoading}</p>
      </div>
    );
  }

  if (planQuery.isError) {
    return (
      <div className="rounded-3xl bg-white p-6 shadow-sm" role="alert">
        <h2 className="text-2xl">{copy.goals.planTitle}</h2>
        <p className="mt-3 text-red-800">
          {userMessageFromApiError(planQuery.error)}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void planQuery.refetch();
          }}
        >
          {copy.goals.retry}
        </button>
      </div>
    );
  }

  if (!plan) {
    return null;
  }

  return (
    <div className="rounded-3xl bg-white p-6 shadow-sm">
      <h2 className="text-2xl">{copy.goals.planTitle}</h2>
      <p className="mt-2 text-lg font-medium">{plan.course_title}</p>
      <p className="mt-3 leading-relaxed text-[var(--muted)]">
        {plan.explanation}
      </p>
      {plan.schedule_hint ? (
        <p className="mt-2 text-sm text-[var(--muted)]">{plan.schedule_hint}</p>
      ) : null}

      <PlanNodes plan={plan} />

      <AdvisoryBlock plan={plan} />

      <p className="mt-4 text-xs text-[var(--muted)]">{plan.disclaimer}</p>

      <div className="mt-6 flex flex-wrap gap-3">
        <button
          type="button"
          className="rounded-full bg-[var(--accent)] px-5 py-3 text-white disabled:opacity-50"
          disabled={busy || !canConfirm}
          onClick={onConfirm}
        >
          {confirmMutation.isPending
            ? copy.goals.planConfirming
            : copy.goals.planConfirm}
        </button>
        <button
          type="button"
          className="rounded-full border border-black/15 px-5 py-3 disabled:opacity-50"
          disabled={busy}
          onClick={onRevise}
        >
          {reviseMutation.isPending
            ? copy.goals.planRevising
            : copy.goals.planRevise}
        </button>
      </div>

      {error ? (
        <p className="mt-4 text-sm text-red-800" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function PlanNodes({ plan }: { plan: PlanDocument }) {
  const nodes = [...plan.path.nodes].sort((a, b) => a.order - b.order);
  return (
    <div className="mt-6">
      <h3 className="text-base font-medium">{copy.goals.planNodes}</h3>
      <ol className="mt-3 space-y-2">
        {nodes.map((node) => (
          <li
            key={node.node_id}
            className="rounded-2xl border border-black/8 bg-[var(--background)] px-4 py-3"
          >
            <span className="text-sm text-[var(--muted)]">{node.order}. </span>
            {node.title}
          </li>
        ))}
      </ol>
    </div>
  );
}

function AdvisoryBlock({ plan }: { plan: PlanDocument }) {
  const advisory = plan.diagnostic_advisory;
  const summary = advisory.capability_summary;
  let narrative: string | null = null;
  if (summary && typeof summary === 'object' && 'narrative' in summary) {
    const n = (summary as { narrative?: unknown }).narrative;
    if (typeof n === 'string') {
      narrative = n;
    }
  }
  if (!narrative && advisory.misconceptions_candidates.length === 0) {
    return null;
  }
  return (
    <div className="mt-6 rounded-2xl bg-[var(--background)] p-4 text-sm">
      {narrative ? <p>{narrative}</p> : null}
      {advisory.misconceptions_candidates.length > 0 ? (
        <ul className="mt-2 list-inside list-disc text-[var(--muted)]">
          {advisory.misconceptions_candidates.map((m) => (
            <li key={m.id}>{m.label}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
