'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth/auth-gate-actions';
import { Link, usePathname } from '@/i18n/navigation';
import { ApiError } from '@/lib/api/errors';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useCreateGoalMutation,
  useDeleteGoalMutation,
  useGoalsListQuery,
  useMeQuery,
} from '@/lib/query/hooks';
import { isUnauthenticated } from '@/lib/query/retry';
import type { GoalStatus } from '@/lib/schemas/goals';

export function GoalsListPage() {
  const t = useTranslations('goals');
  const tGate = useTranslations('gate');
  const apiErrorMessage = useApiErrorMessage();
  const pathname = usePathname();
  const [draft, setDraft] = useState('');
  const [toast, setToast] = useState<{
    message: string;
    kind: 'success' | 'error' | 'info';
  } | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);

  const showToast = useCallback(
    (message: string, kind: 'success' | 'error' | 'info' = 'info') => {
      if (toastTimerRef.current) {
        window.clearTimeout(toastTimerRef.current);
      }
      setToast({ message, kind });
      toastTimerRef.current = window.setTimeout(() => setToast(null), 6000);
    },
    []
  );

  const deleteErrorMessage = (error: unknown) => {
    if (error instanceof ApiError && error.code === 'DELETE_NOT_READY') {
      return t('deleteBlocked');
    }
    if (
      error instanceof ApiError &&
      error.code === 'RESOURCE_PREPARE_UNAVAILABLE'
    ) {
      return t('deleteUnavailable');
    }
    return apiErrorMessage(error);
  };

  useEffect(() => {
    return () => {
      if (toastTimerRef.current) {
        window.clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  const statusLabel = useCallback(
    (status: GoalStatus) =>
      t.has(`status.${status}`)
        ? t(`status.${status}` as 'status.draft')
        : status,
    [t]
  );

  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const goalsQuery = useGoalsListQuery(authenticated);
  const createMutation = useCreateGoalMutation();
  const deleteMutation = useDeleteGoalMutation();
  const [pendingDelete, setPendingDelete] = useState<{
    id: string;
    text: string;
  } | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (pendingDelete && dialog && !dialog.open) {
      dialog.showModal();
    }
  }, [pendingDelete]);

  const onCreate = () => {
    const text = draft.trim();
    if (!text) {
      showToast(t('createNeedText'));
      return;
    }
    createMutation.mutate(
      { raw_text: text },
      {
        onSuccess: (goal) => {
          setDraft('');
          showToast(t('dashboard.createdAck', { text: goal.raw_text }));
        },
        onError: (err) => {
          showToast(apiErrorMessage(err), 'error');
        },
      }
    );
  };

  if (meQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(meQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void meQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="py-12">
        <h1 className="text-4xl">{tGate('goalsTitle')}</h1>
        <p className="mt-4 max-w-lg text-[var(--muted)]">
          {tGate('goalsBody')}
        </p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
        {toast ? (
          <p className="mt-6 text-sm text-[var(--muted)]" role="status">
            {toast.message}
          </p>
        ) : null}
      </section>
    );
  }

  if (goalsQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-[var(--muted)]">{t('loading')}</p>
      </section>
    );
  }

  if (goalsQuery.isError) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(goalsQuery.error) || t('loadError')}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-5 py-2"
          onClick={() => {
            void goalsQuery.refetch();
          }}
        >
          {t('retry')}
        </button>
      </section>
    );
  }

  const items = goalsQuery.data?.items ?? [];

  return (
    <section className="mx-auto max-w-7xl py-8">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onCreate();
        }}
      >
        <p className="text-sm text-[var(--slate)]">{t('chatLead')}</p>
        <label htmlFor="goal-raw-text" className="sr-only">
          {t('createLabel')}
        </label>
        <div className="la-composer">
          <textarea
            id="goal-raw-text"
            className="max-h-40 min-h-32 flex-1 resize-none px-2 py-2"
            rows={2}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={t('createPlaceholder')}
            maxLength={4000}
            disabled={createMutation.isPending}
          />
          <button
            type="submit"
            className="la-btn"
            disabled={createMutation.isPending}
          >
            {createMutation.isPending ? t('creating') : t('chatSend')}
          </button>
        </div>
      </form>

      {items.length === 0 ? (
        <p className="mt-8 text-sm text-[var(--slate)]">{t('empty')}</p>
      ) : (
        <ul className="mt-8" aria-label={t('historyLabel')}>
          {items.map((goal) => (
            <li
              key={goal.id}
              className="flex items-center gap-4 border-b border-[var(--bone)]"
            >
              <Link
                href={`/goals/${goal.id}`}
                className="flex min-w-0 flex-1 items-center justify-between gap-4 py-3 text-sm"
              >
                <span className="truncate">{goal.raw_text}</span>
                <span className="shrink-0 text-xs text-[var(--slate)]">
                  {statusLabel(goal.status)}
                </span>
              </Link>
              <button
                type="button"
                className="la-delete-action ml-auto shrink-0"
                onClick={() =>
                  setPendingDelete({ id: goal.id, text: goal.raw_text })
                }
                disabled={deleteMutation.isPending}
                aria-label={`${t('deleteGoal')}：${goal.raw_text}`}
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 20 20"
                  fill="none"
                  width="16"
                  height="16"
                >
                  <path
                    d="M3.5 5.5h13M8 3.5h4M5.5 5.5l.7 10h7.6l.7-10M8 8v5M12 8v5"
                    stroke="currentColor"
                    strokeWidth="1.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
                {t('deleteGoal')}
              </button>
            </li>
          ))}
        </ul>
      )}
      {toast ? (
        <div
          className="la-goal-notice"
          role={toast.kind === 'error' ? 'alert' : 'status'}
        >
          <span>{toast.message}</span>
          <button
            type="button"
            onClick={() => setToast(null)}
            aria-label={t('dismissNotice')}
          >
            ×
          </button>
        </div>
      ) : null}
      {pendingDelete ? (
        <dialog
          ref={dialogRef}
          className="la-delete-dialog"
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="delete-goal-title"
          aria-describedby="delete-goal-description"
          onCancel={(event) => {
            if (deleteMutation.isPending) {
              event.preventDefault();
            } else {
              setPendingDelete(null);
            }
          }}
        >
          <div className="p-6 sm:p-8">
            <div className="la-delete-dialog-icon" aria-hidden="true">
              !
            </div>
            <h2 id="delete-goal-title" className="mt-5">
              {t('deleteGoalTitle')}
            </h2>
            <p
              id="delete-goal-description"
              className="mt-3 text-sm leading-6 text-[var(--slate)]"
            >
              {t('deleteGoalBody', { text: pendingDelete.text })}
            </p>
            <div className="mt-7 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <button
                type="button"
                className="la-btn-secondary"
                onClick={() => setPendingDelete(null)}
                disabled={deleteMutation.isPending}
              >
                {t('deleteCancel')}
              </button>
              <button
                type="button"
                className="la-btn-danger"
                onClick={() => {
                  setPendingDelete(null);
                  showToast(t('deleteWorking'));
                  deleteMutation.mutate(pendingDelete.id, {
                    onSuccess: (result) => {
                      showToast(
                        result.status === 'deleted'
                          ? t('deleteSuccess')
                          : t('deleteProcessing'),
                        result.status === 'deleted' ? 'success' : 'info'
                      );
                    },
                    onError: (error) => {
                      showToast(deleteErrorMessage(error), 'error');
                    },
                  });
                }}
                disabled={deleteMutation.isPending}
              >
                {deleteMutation.isPending
                  ? t('deleteWorking')
                  : t('deleteConfirm')}
              </button>
            </div>
          </div>
        </dialog>
      ) : null}
    </section>
  );
}
