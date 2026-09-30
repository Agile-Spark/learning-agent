'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth-gate-actions';
import { Link, usePathname } from '@/i18n/navigation';
import { ApiError } from '@/lib/api/errors';
import { archiveGoal } from '@/lib/api/goals';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import {
  useDeleteGoalMutation,
  useGoalsListPagesQuery,
  useMeQuery,
} from '@/lib/query/hooks';
import { queryKeys } from '@/lib/query/keys';
import { isUnauthenticated } from '@/lib/query/retry';
import type { GoalListSort, GoalPhase } from '@/lib/schemas/goals';
import { TrashBin } from '@gravity-ui/icons';
import {
  Alert,
  Button,
  CloseButton,
  ListBox,
  Modal,
  Select,
} from '@heroui/react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

export function GoalsListPage() {
  const t = useTranslations('goals');
  const tGate = useTranslations('gate');
  const apiErrorMessage = useApiErrorMessage();
  const pathname = usePathname();
  const [toast, setToast] = useState<{
    message: string;
    kind: 'success' | 'error' | 'info';
  } | null>(null);
  const toastTimerRef = useRef<number | null>(null);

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

  const [statusFilter, setStatusFilter] = useState<GoalPhase | undefined>();
  const [sort, setSort] = useState<GoalListSort>('updated_at');
  const statusLabel = useCallback(
    (status: string) =>
      t.has(`phase.${status}`)
        ? t(`phase.${status}` as 'phase.confirmed')
        : status,
    [t]
  );
  const meQuery = useMeQuery();
  const authenticated = meQuery.isSuccess;
  const goalsQuery = useGoalsListPagesQuery(authenticated, statusFilter, sort);
  const [cursorResetVersion, setCursorResetVersion] = useState(0);
  const queryClient = useQueryClient();
  const listError = goalsQuery.error;
  const cursorExpired =
    listError instanceof ApiError && listError.code === 'CURSOR_EXPIRED';
  useEffect(() => {
    if (cursorExpired) {
      void queryClient.resetQueries({
        queryKey: [...queryKeys.goals, 'list', statusFilter ?? 'all', sort],
        exact: true,
      });
    }
  }, [cursorExpired, queryClient, statusFilter, sort]);
  const [pendingArchive, setPendingArchive] = useState<{
    id: string;
    text: string;
  } | null>(null);
  const archiveMutation = useMutation({
    mutationFn: (id: string) => archiveGoal(id),
    onSuccess: async () => {
      setPendingArchive(null);
      showToast(t('archiveSuccess'), 'success');
      await queryClient.invalidateQueries({ queryKey: queryKeys.goals });
    },
    onError: (error) => showToast(apiErrorMessage(error), 'error'),
  });
  const deleteMutation = useDeleteGoalMutation();
  const [pendingDelete, setPendingDelete] = useState<{
    id: string;
    text: string;
  } | null>(null);

  if (meQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-muted">{t('loading')}</p>
      </section>
    );
  }

  if (meQuery.isError && !isUnauthenticated(meQuery.error)) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(meQuery.error) || t('loadError')}
        </p>
        <Button
          className="mt-4"
          variant="secondary"
          onPress={() => void meQuery.refetch()}
        >
          {t('retry')}
        </Button>
      </section>
    );
  }

  if (!authenticated) {
    return (
      <section className="py-12">
        <h1 className="text-4xl">{tGate('goalsTitle')}</h1>
        <p className="mt-4 max-w-lg text-muted">{tGate('goalsBody')}</p>
        <AuthGateActions returnPath={pathname} className="mt-8" />
        {toast ? (
          <p className="mt-6 text-sm text-muted" role="status">
            {toast.message}
          </p>
        ) : null}
      </section>
    );
  }

  if (goalsQuery.isPending) {
    return (
      <section className="py-16" aria-busy="true" role="status">
        <p className="text-muted">{t('loading')}</p>
      </section>
    );
  }

  if (goalsQuery.isError && !goalsQuery.data) {
    return (
      <section className="py-16" role="alert">
        <p className="text-red-800">
          {apiErrorMessage(goalsQuery.error) || t('loadError')}
        </p>
        <Button
          className="mt-4"
          variant="secondary"
          onPress={() => void goalsQuery.refetch()}
        >
          {t('retry')}
        </Button>
      </section>
    );
  }

  const items = goalsQuery.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <section className="mx-auto max-w-7xl py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t('title')}</h1>
        <Link href="/goals/create" className="font-medium text-accent">
          {t('createSubmit')}
        </Link>
      </div>
      <div className="mt-6 flex flex-wrap gap-4">
        <Select
          aria-label={t('list.filter')}
          value={statusFilter ?? 'all'}
          onChange={(value) => {
            setCursorResetVersion((value) => value + 1);
            setStatusFilter(value === 'all' ? undefined : (value as GoalPhase));
          }}
          variant="secondary"
        >
          <Select.Trigger className="min-w-44">
            <Select.Value />
            <Select.Indicator />
          </Select.Trigger>
          <Select.Popover>
            <ListBox>
              {[
                'all',
                'pending_confirmation',
                'confirmed',
                'studying',
                'completed',
                'archived',
                'deleted',
              ].map((value) => (
                <ListBox.Item
                  id={value}
                  key={value}
                  textValue={
                    value === 'all' ? t('list.all') : statusLabel(value)
                  }
                >
                  {value === 'all' ? t('list.all') : statusLabel(value)}
                  <ListBox.ItemIndicator />
                </ListBox.Item>
              ))}
            </ListBox>
          </Select.Popover>
        </Select>
        <Select
          aria-label={t('list.sort')}
          value={sort}
          onChange={(value) => {
            setCursorResetVersion((value) => value + 1);
            setSort(value as GoalListSort);
          }}
          variant="secondary"
        >
          <Select.Trigger className="min-w-44">
            <Select.Value />
            <Select.Indicator />
          </Select.Trigger>
          <Select.Popover>
            <ListBox>
              {['updated_at', 'created_at', 'progress'].map((value) => (
                <ListBox.Item
                  id={value}
                  key={value}
                  textValue={t(
                    `list.sorts.${value}` as 'list.sorts.updated_at'
                  )}
                >
                  {t(`list.sorts.${value}` as 'list.sorts.updated_at')}
                  <ListBox.ItemIndicator />
                </ListBox.Item>
              ))}
            </ListBox>
          </Select.Popover>
        </Select>
      </div>
      {cursorExpired || cursorResetVersion > 0 ? (
        <p className="mt-4 text-sm text-muted" role="status">
          {t('list.cursorExpired')}
        </p>
      ) : null}
      {items.length === 0 ? (
        <div className="mt-8 rounded-2xl border border-border p-6">
          <p className="text-muted">
            {statusFilter ? t('list.filteredEmpty') : t('empty')}
          </p>
          {statusFilter ? (
            <Button
              className="mt-4"
              variant="secondary"
              onPress={() => setStatusFilter(undefined)}
            >
              {t('list.clearFilter')}
            </Button>
          ) : (
            <Link
              href="/goals/create"
              className="mt-4 inline-block font-medium text-accent"
            >
              {t('createSubmit')}
            </Link>
          )}
        </div>
      ) : (
        <ul className="mt-8" aria-label={t('historyLabel')}>
          {items.map((goal) => (
            <li
              key={goal.id}
              className="flex flex-wrap items-center gap-4 border-b border-border py-2"
            >
              <Link
                href={
                  goal.goal_phase === 'pending_confirmation'
                    ? `/goals/create?goalId=${goal.id}`
                    : `/goals/${goal.id}`
                }
                className="flex min-w-0 flex-1 items-center justify-between gap-4 py-3 text-sm"
              >
                <span className="min-w-0 break-words">{goal.raw_text}</span>
                <span className="shrink-0 text-xs text-muted">
                  {statusLabel(goal.goal_phase ?? goal.status)}
                  {goal.learning_progress ? (
                    <span className="ml-2">
                      {t('learningProgressCount', {
                        completed: goal.learning_progress.completed_count,
                        total: goal.learning_progress.total_count,
                      })}
                    </span>
                  ) : null}
                </span>
              </Link>
              {goal.goal_phase === 'completed' ? (
                <Button
                  size="sm"
                  variant="secondary"
                  isDisabled={archiveMutation.isPending}
                  onPress={() =>
                    setPendingArchive({ id: goal.id, text: goal.raw_text })
                  }
                >
                  {t('archiveGoal')}
                </Button>
              ) : null}
              {goal.goal_phase === 'pending_confirmation' ||
              goal.goal_phase === 'confirmed' ||
              goal.goal_phase === 'completed' ? (
                <Button
                  size="sm"
                  variant="danger"
                  isDisabled={deleteMutation.isPending}
                  aria-label={`${t('deleteGoal')}：${goal.raw_text}`}
                  onPress={() =>
                    setPendingDelete({ id: goal.id, text: goal.raw_text })
                  }
                >
                  <TrashBin className="size-4" />
                  {t('deleteGoal')}
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {goalsQuery.isError && items.length > 0 ? (
        <p className="mt-4 text-sm text-danger" role="alert">
          {apiErrorMessage(goalsQuery.error)}
        </p>
      ) : null}
      {goalsQuery.hasNextPage ? (
        <Button
          className="mt-6"
          variant="secondary"
          isPending={goalsQuery.isFetchingNextPage}
          onPress={() => void goalsQuery.fetchNextPage()}
        >
          {goalsQuery.isFetchingNextPage
            ? t('list.loadingMore')
            : t('list.loadMore')}
        </Button>
      ) : null}
      {toast ? (
        <Alert
          className="mt-6"
          status={
            toast.kind === 'error'
              ? 'danger'
              : toast.kind === 'success'
                ? 'success'
                : 'accent'
          }
        >
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>{toast.message}</Alert.Description>
          </Alert.Content>
          <CloseButton
            aria-label={t('dismissNotice')}
            onPress={() => setToast(null)}
          />
        </Alert>
      ) : null}
      <Modal.Backdrop
        isOpen={pendingArchive !== null}
        onOpenChange={(open) => {
          if (!open && !archiveMutation.isPending) setPendingArchive(null);
        }}
      >
        <Modal.Container>
          <Modal.Dialog role="alertdialog">
            <Modal.Header>
              <Modal.Heading>{t('archiveTitle')}</Modal.Heading>
            </Modal.Header>
            <Modal.Body>
              <p className="text-sm text-muted">
                {pendingArchive
                  ? t('archiveBody', { text: pendingArchive.text })
                  : null}
              </p>
            </Modal.Body>
            <Modal.Footer>
              <Button
                variant="secondary"
                isDisabled={archiveMutation.isPending}
                onPress={() => setPendingArchive(null)}
              >
                {t('deleteCancel')}
              </Button>
              <Button
                isPending={archiveMutation.isPending}
                onPress={() => {
                  if (pendingArchive) archiveMutation.mutate(pendingArchive.id);
                }}
              >
                {t('archiveConfirm')}
              </Button>
            </Modal.Footer>
          </Modal.Dialog>
        </Modal.Container>
      </Modal.Backdrop>
      <Modal.Backdrop
        isOpen={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open && !deleteMutation.isPending) {
            setPendingDelete(null);
          }
        }}
      >
        <Modal.Container>
          <Modal.Dialog role="alertdialog">
            <Modal.Header>
              <Modal.Heading>{t('deleteGoalTitle')}</Modal.Heading>
            </Modal.Header>
            <Modal.Body>
              <p className="text-sm leading-6 text-muted">
                {pendingDelete
                  ? t('deleteGoalBody', { text: pendingDelete.text })
                  : null}
              </p>
            </Modal.Body>
            <Modal.Footer>
              <Button
                variant="secondary"
                isDisabled={deleteMutation.isPending}
                onPress={() => setPendingDelete(null)}
              >
                {t('deleteCancel')}
              </Button>
              <Button
                variant="danger"
                isPending={deleteMutation.isPending}
                onPress={() => {
                  if (!pendingDelete) {
                    return;
                  }
                  const id = pendingDelete.id;
                  setPendingDelete(null);
                  showToast(t('deleteWorking'));
                  deleteMutation.mutate(id, {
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
              >
                {deleteMutation.isPending
                  ? t('deleteWorking')
                  : t('deleteConfirm')}
              </Button>
            </Modal.Footer>
          </Modal.Dialog>
        </Modal.Container>
      </Modal.Backdrop>
    </section>
  );
}
