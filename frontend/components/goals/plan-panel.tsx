'use client';

import { type ReactNode, useRef, useState, useSyncExternalStore } from 'react';
import { useTranslations } from 'next-intl';
import { LiveText, StreamFailure } from '@/components/stream/live-text';
import { ApiError } from '@/lib/api/errors';
import { createStreamFields, type StreamFields } from '@/lib/api/stream';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useAbandonPlanMutation,
  useConfirmPlanMutation,
  usePlanQuery,
  useRefinePlanMutation,
  useRetryPlanMutation,
  useUpdatePlanMutation,
} from '@/lib/query/hooks';
import {
  canShowConfirmPage,
  nextNodeId,
  reindexNodes,
  type SyllabusDraft,
  syllabusIsComplete,
  type SyllabusNode,
} from '@/lib/schemas/goals';

const MAX_NODES = 6;

function regenStorageKey(goalId: string): string {
  return `la.plan.regenerating.${goalId}`;
}

function readRegenerating(goalId: string): boolean {
  if (typeof window === 'undefined') {
    return false;
  }
  return window.sessionStorage.getItem(regenStorageKey(goalId)) === '1';
}

function writeRegenerating(goalId: string, value: boolean) {
  if (typeof window === 'undefined') {
    return;
  }
  if (value) {
    window.sessionStorage.setItem(regenStorageKey(goalId), '1');
  } else {
    window.sessionStorage.removeItem(regenStorageKey(goalId));
  }
}

type Props = {
  goalId: string;
  enabled: boolean;
  onConfirmed: () => void;
  liveSyllabus?: StreamFields | null;
};

function LiveSyllabus({ fields }: { fields: StreamFields }) {
  const spoken = fields.text || fields.assistant_message;
  return (
    <div className="space-y-3">
      {fields.title ? (
        <p className="text-lg text-[var(--onyx)]">{fields.title}</p>
      ) : null}
      <LiveText text={spoken} active />
      {fields.nodes.length > 0 ? (
        <ol className="space-y-2">
          {fields.nodes.map((node) => (
            <li key={node.node_id}>
              <p className="font-medium text-[var(--ink)]">
                {node.order}. {node.title}
              </p>
              {node.lesson_script ? (
                <p className="mt-1 whitespace-pre-wrap text-[var(--slate)]">
                  {node.lesson_script}
                </p>
              ) : null}
            </li>
          ))}
        </ol>
      ) : null}
      {fields.completion_project ? (
        <p className="whitespace-pre-wrap text-[var(--ink)]">
          {fields.completion_project}
        </p>
      ) : null}
    </div>
  );
}

export function PlanPanel({
  goalId,
  enabled,
  onConfirmed,
  liveSyllabus = null,
}: Props) {
  const t = useTranslations('goals');
  const apiErrorMessage = useApiErrorMessage();
  const planQuery = usePlanQuery(goalId, enabled, true);
  const confirmMutation = useConfirmPlanMutation(goalId);
  const updateMutation = useUpdatePlanMutation(goalId);
  const refineMutation = useRefinePlanMutation(goalId);
  const abandonMutation = useAbandonPlanMutation(goalId);
  const retryMutation = useRetryPlanMutation(goalId);

  const [draft, setDraft] = useState<SyllabusDraft | null>(null);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refineText, setRefineText] = useState('');
  const [chat, setChat] = useState<
    Array<{ role: 'user' | 'assistant'; text: string }>
  >([]);
  const [refineBlocked, setRefineBlocked] = useState(false);
  const [localRegen, setLocalRegen] = useState(false);
  const [live, setLive] = useState<StreamFields | null>(null);
  const [streamFailed, setStreamFailed] = useState(false);
  const lastKindRef = useRef<'retry' | 'abandon' | 'refine' | null>(null);
  const lastRefineRef = useRef('');
  const storedRegen = useSyncExternalStore(
    () => () => undefined,
    () => readRegenerating(goalId),
    () => false
  );

  const view = planQuery.data;
  const phase = view?.phase;
  const regenerating = localRegen || storedRegen || abandonMutation.isPending;
  const serverStamp = view
    ? `${view.phase}:${view.refine_round}:${view.plan?.title ?? ''}:${view.plan?.nodes.length ?? 0}`
    : '';
  const [seenStamp, setSeenStamp] = useState('');
  if (view && serverStamp !== seenStamp) {
    setSeenStamp(serverStamp);
    if (view.phase === 'generating') {
      setDraft(null);
      setDirty(false);
    } else if (view.phase === 'generation_failed') {
      setDraft(null);
      setDirty(false);
      writeRegenerating(goalId, false);
      setLocalRegen(false);
    } else if (view.phase === 'awaiting_confirmation' && view.plan && !dirty) {
      writeRegenerating(goalId, false);
      setLocalRegen(false);
      setDraft(view.plan);
    }
  }

  const editorDraft =
    draft ??
    (view && canShowConfirmPage(view) && !regenerating ? view.plan : null);

  const busy =
    confirmMutation.isPending ||
    updateMutation.isPending ||
    refineMutation.isPending ||
    abandonMutation.isPending ||
    retryMutation.isPending;

  const complete = syllabusIsComplete(editorDraft);
  const refineLimitReached =
    refineBlocked || (view ? view.refine_round >= view.refine_limit : false);

  const editDraft = (next: SyllabusDraft) => {
    setDraft(next);
    setDirty(true);
    setError(null);
  };

  const onConfirm = async () => {
    const currentDraft = editorDraft;
    if (!currentDraft || !syllabusIsComplete(currentDraft)) {
      setError(t('planIncomplete'));
      return;
    }
    setError(null);
    try {
      let current = currentDraft;
      if (dirty) {
        const saved = await updateMutation.mutateAsync(current);
        if (saved.phase !== 'awaiting_confirmation' || !saved.plan) {
          setError(t('planConfirmFailed'));
          return;
        }
        current = saved.plan;
        setDraft(saved.plan);
        setDirty(false);
      }
      const confirmed = await confirmMutation.mutateAsync({});
      if (confirmed.goal_status !== 'active') {
        setDraft(current);
        setError(t('planConfirmFailed'));
        return;
      }
      onConfirmed();
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === 'PLAN_INCOMPLETE'
          ? t('planIncomplete')
          : `${t('planConfirmFailed')} ${apiErrorMessage(err)}`
      );
    }
  };

  const beginLive = (kind: 'retry' | 'abandon' | 'refine') => {
    lastKindRef.current = kind;
    setStreamFailed(false);
    setLive(createStreamFields());
  };

  const onVisible = (fields: StreamFields) => {
    setLive(fields);
  };

  const clearLive = () => {
    setLive(null);
  };

  const failLive = () => {
    setLive(null);
    setStreamFailed(true);
  };

  const onAbandon = () => {
    setError(null);
    setDraft(null);
    setDirty(false);
    setChat([]);
    writeRegenerating(goalId, true);
    setLocalRegen(true);
    beginLive('abandon');
    abandonMutation.mutate(
      { onVisible },
      {
        onSuccess: () => {
          clearLive();
        },
        onError: (err) => {
          writeRegenerating(goalId, false);
          setLocalRegen(false);
          failLive();
          setError(apiErrorMessage(err));
          void planQuery.refetch();
        },
      }
    );
  };

  const runRetry = () => {
    setError(null);
    setDraft(null);
    beginLive('retry');
    retryMutation.mutate(
      { onVisible },
      {
        onSuccess: () => {
          clearLive();
        },
        onError: (err) => {
          failLive();
          setError(apiErrorMessage(err));
        },
      }
    );
  };

  const onRefine = () => {
    const message = refineText.trim();
    if (!message || refineLimitReached) {
      return;
    }
    setError(null);
    setChat((prev) => [...prev, { role: 'user', text: message }]);
    setRefineText('');
    lastRefineRef.current = message;
    beginLive('refine');
    refineMutation.mutate(
      { message, onVisible },
      {
        onSuccess: (res) => {
          clearLive();
          const note = res.assistant_message.trim() || t('refineChatOnly');
          setChat((prev) => [...prev, { role: 'assistant', text: note }]);
          if (res.updated && res.plan) {
            setDraft(res.plan);
            setDirty(false);
          }
          if (res.refine_round >= res.refine_limit) {
            setRefineBlocked(true);
          }
        },
        onError: (err) => {
          failLive();
          if (err instanceof ApiError && err.code === 'REFINE_LIMIT_REACHED') {
            setRefineBlocked(true);
          }
          setError(apiErrorMessage(err));
        },
      }
    );
  };

  if (planQuery.isPending && !view) {
    return (
      <PhaseCard title={t('planTitle')} busy>
        <p>{t('planLoading')}</p>
      </PhaseCard>
    );
  }

  if (planQuery.isError && !view) {
    return (
      <PhaseCard title={t('planTitle')} alert>
        <p>{apiErrorMessage(planQuery.error) || t('loadError')}</p>
        <button
          type="button"
          className="la-btn-secondary mt-4"
          onClick={() => {
            void planQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </PhaseCard>
    );
  }

  if (
    !view ||
    phase === 'generating' ||
    (regenerating &&
      phase !== 'awaiting_confirmation' &&
      phase !== 'generation_failed')
  ) {
    return (
      <PhaseCard
        title={regenerating ? t('regeneratingTitle') : t('generatingTitle')}
        busy={!streamFailed}
        alert={streamFailed}
      >
        {streamFailed ? (
          <>
            <p>{t('generationFailedBody')}</p>
            <div className="mt-4">
              <StreamFailure
                onRetry={() => {
                  if (lastKindRef.current === 'abandon') {
                    onAbandon();
                    return;
                  }
                  runRetry();
                }}
              />
            </div>
          </>
        ) : live || liveSyllabus ? (
          <LiveSyllabus fields={live ?? liveSyllabus!} />
        ) : (
          <p>{regenerating ? t('regeneratingBody') : t('generatingBody')}</p>
        )}
      </PhaseCard>
    );
  }

  if (phase === 'generation_failed' || !editorDraft) {
    if (live) {
      return (
        <PhaseCard title={t('generatingTitle')} busy>
          <LiveSyllabus fields={live} />
        </PhaseCard>
      );
    }
    return (
      <PhaseCard title={t('generationFailedTitle')} alert>
        <p>{t('generationFailedBody')}</p>
        {view.error_code ? (
          <p className="mt-2 text-sm">
            {apiErrorMessageCode(view.error_code, t)}
          </p>
        ) : null}
        <div className="mt-4">
          <StreamFailure onRetry={runRetry} />
        </div>
        {error ? (
          <p className="la-error mt-4 text-sm" role="alert">
            {error}
          </p>
        ) : null}
      </PhaseCard>
    );
  }

  const formDraft = editorDraft;

  return (
    <div className="la-card-lg">
      <h2 className="text-2xl">{t('planTitle')}</h2>
      <p className="mt-2 text-sm text-[var(--muted)]">{t('planSameDraft')}</p>

      <label className="mt-6 block text-sm font-medium" htmlFor="plan-title">
        {t('planDraftTitle')}
      </label>
      <input
        id="plan-title"
        className="mt-2 w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)]"
        value={formDraft.title}
        maxLength={80}
        disabled={busy}
        onChange={(event) => {
          editDraft({ ...formDraft, title: event.target.value });
        }}
      />

      <div className="mt-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-base font-medium">{t('planNodes')}</h3>
          <button
            type="button"
            className="la-btn-secondary disabled:opacity-50"
            disabled={busy || formDraft.nodes.length >= MAX_NODES}
            onClick={() => {
              const node: SyllabusNode = {
                node_id: nextNodeId(formDraft.nodes),
                order: formDraft.nodes.length + 1,
                title: '',
                lesson_script: '',
              };
              editDraft({
                ...formDraft,
                nodes: reindexNodes([...formDraft.nodes, node]),
              });
            }}
          >
            {t('addNode')}
          </button>
        </div>
        {formDraft.nodes.length >= MAX_NODES ? (
          <p className="mt-2 text-sm text-[var(--muted)]">{t('nodeLimit')}</p>
        ) : null}
        {formDraft.nodes.length === 0 ? (
          <p className="mt-3 text-sm text-[var(--muted)]">{t('pathEmpty')}</p>
        ) : (
          <ol className="mt-3 space-y-3">
            {formDraft.nodes.map((node, index) => (
              <li
                key={node.node_id}
                className="rounded-2xl border border-black/8 bg-[var(--background)] px-4 py-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm text-[var(--muted)]">
                    {t('nodeOrder', { order: node.order })}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="text-sm underline disabled:opacity-50"
                      disabled={busy || index === 0}
                      onClick={() => {
                        const nodes = [...formDraft.nodes];
                        const previous = nodes[index - 1];
                        const current = nodes[index];
                        if (!previous || !current) {
                          return;
                        }
                        nodes[index - 1] = current;
                        nodes[index] = previous;
                        editDraft({ ...formDraft, nodes: reindexNodes(nodes) });
                      }}
                    >
                      {t('moveUp')}
                    </button>
                    <button
                      type="button"
                      className="text-sm underline disabled:opacity-50"
                      disabled={busy || index === formDraft.nodes.length - 1}
                      onClick={() => {
                        const nodes = [...formDraft.nodes];
                        const next = nodes[index + 1];
                        const current = nodes[index];
                        if (!next || !current) {
                          return;
                        }
                        nodes[index + 1] = current;
                        nodes[index] = next;
                        editDraft({ ...formDraft, nodes: reindexNodes(nodes) });
                      }}
                    >
                      {t('moveDown')}
                    </button>
                    <button
                      type="button"
                      className="text-sm underline disabled:opacity-50"
                      disabled={busy}
                      onClick={() => {
                        editDraft({
                          ...formDraft,
                          nodes: reindexNodes(
                            formDraft.nodes.filter(
                              (item) => item.node_id !== node.node_id
                            )
                          ),
                        });
                      }}
                    >
                      {t('removeNode')}
                    </button>
                  </div>
                </div>
                <label
                  className="mt-3 block text-sm"
                  htmlFor={`node-title-${node.node_id}`}
                >
                  {t('nodeTitle')}
                </label>
                <input
                  id={`node-title-${node.node_id}`}
                  className="mt-1 w-full rounded-2xl border border-black/10 bg-white px-3 py-2 outline-none focus:border-[var(--accent)]"
                  value={node.title}
                  disabled={busy}
                  onChange={(event) => {
                    editDraft({
                      ...formDraft,
                      nodes: formDraft.nodes.map((item) =>
                        item.node_id === node.node_id
                          ? { ...item, title: event.target.value }
                          : item
                      ),
                    });
                  }}
                />
                <label
                  className="mt-3 block text-sm"
                  htmlFor={`node-script-${node.node_id}`}
                >
                  {t('lessonScript')}
                </label>
                <textarea
                  id={`node-script-${node.node_id}`}
                  className="mt-1 w-full rounded-2xl border border-black/10 bg-white px-3 py-2 outline-none focus:border-[var(--accent)]"
                  rows={4}
                  value={node.lesson_script}
                  disabled={busy}
                  onChange={(event) => {
                    editDraft({
                      ...formDraft,
                      nodes: formDraft.nodes.map((item) =>
                        item.node_id === node.node_id
                          ? { ...item, lesson_script: event.target.value }
                          : item
                      ),
                    });
                  }}
                />
              </li>
            ))}
          </ol>
        )}
      </div>

      <label
        className="mt-6 block text-sm font-medium"
        htmlFor="completion-project"
      >
        {t('completionProject')}
      </label>
      <textarea
        id="completion-project"
        className="mt-2 w-full rounded-2xl border border-black/10 bg-[var(--background)] px-4 py-3 outline-none focus:border-[var(--accent)]"
        rows={4}
        value={formDraft.completion_project}
        disabled={busy}
        onChange={(event) => {
          editDraft({ ...formDraft, completion_project: event.target.value });
        }}
      />

      <section className="mt-6 rounded-2xl bg-[var(--background)] p-4">
        <h3 className="text-base font-medium">{t('refineTitle')}</h3>
        <div className="mt-3 space-y-2" aria-live="polite">
          {chat.length === 0 ? (
            <p className="text-sm text-[var(--muted)]">{t('refineEmpty')}</p>
          ) : (
            chat.map((line, index) => (
              <p key={`${line.role}-${index}`} className="text-sm">
                <span className="font-medium">
                  {line.role === 'user' ? t('refineYou') : t('refineAssistant')}
                  ：
                </span>
                {line.text}
              </p>
            ))
          )}
          {live && lastKindRef.current === 'refine' ? (
            <LiveText text={live.assistant_message || live.text} active />
          ) : null}
          {streamFailed && lastKindRef.current === 'refine' ? (
            <StreamFailure
              onRetry={() => {
                if (!lastRefineRef.current) {
                  return;
                }
                setRefineText(lastRefineRef.current);
                setError(null);
                beginLive('refine');
                refineMutation.mutate(
                  { message: lastRefineRef.current, onVisible },
                  {
                    onSuccess: (res) => {
                      clearLive();
                      const note =
                        res.assistant_message.trim() || t('refineChatOnly');
                      setChat((prev) => [
                        ...prev,
                        { role: 'assistant', text: note },
                      ]);
                      if (res.updated && res.plan) {
                        setDraft(res.plan);
                        setDirty(false);
                      }
                    },
                    onError: (err) => {
                      failLive();
                      setError(apiErrorMessage(err));
                    },
                  }
                );
              }}
            />
          ) : null}
        </div>
        {refineLimitReached ? (
          <p className="mt-3 text-sm" role="status">
            {t('refineLimit')}
          </p>
        ) : (
          <div className="mt-3 flex flex-col gap-3 sm:flex-row">
            <label className="sr-only" htmlFor="plan-refine">
              {t('refinePlaceholder')}
            </label>
            <input
              id="plan-refine"
              className="w-full rounded-2xl border border-black/10 bg-white px-4 py-2 outline-none focus:border-[var(--accent)]"
              value={refineText}
              disabled={busy}
              placeholder={t('refinePlaceholder')}
              onChange={(event) => setRefineText(event.target.value)}
            />
            <button
              type="button"
              className="la-btn-secondary disabled:opacity-50"
              disabled={busy || !refineText.trim()}
              onClick={onRefine}
            >
              {refineMutation.isPending ? t('refineSending') : t('refineSend')}
            </button>
          </div>
        )}
      </section>

      {!complete ? (
        <p className="mt-4 text-sm text-[var(--muted)]" role="status">
          {t('planIncomplete')}
        </p>
      ) : null}

      <div className="mt-6 flex flex-wrap gap-3">
        <button
          type="button"
          className="la-btn disabled:opacity-50"
          disabled={busy || !complete}
          onClick={() => {
            void onConfirm();
          }}
        >
          {confirmMutation.isPending || updateMutation.isPending
            ? t('planConfirming')
            : t('planConfirm')}
        </button>
        <button
          type="button"
          className="la-btn-secondary disabled:opacity-50"
          disabled={busy}
          onClick={onAbandon}
        >
          {abandonMutation.isPending ? t('planAbandoning') : t('planAbandon')}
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

function PhaseCard({
  title,
  children,
  busy = false,
  alert = false,
}: {
  title: string;
  children: ReactNode;
  busy?: boolean;
  alert?: boolean;
}) {
  return (
    <div
      className="la-card-lg"
      role={alert ? 'alert' : 'status'}
      aria-busy={busy || undefined}
    >
      <h2 className="text-2xl">{title}</h2>
      <div className={`mt-3 ${alert ? 'text-red-800' : 'text-[var(--muted)]'}`}>
        {children}
      </div>
    </div>
  );
}

function apiErrorMessageCode(
  code: string,
  t: ReturnType<typeof useTranslations>
): string {
  if (code === 'PLAN_GENERATION_FAILED') {
    return t('generationFailedBody');
  }
  return code;
}
