'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { AuthGateActions } from '@/components/auth-gate-actions';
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
import { TrashBin } from '@gravity-ui/icons';
import {
  Alert,
  Button,
  CloseButton,
  Label,
  Modal,
  TextArea,
  TextField,
} from '@heroui/react';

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

  if (goalsQuery.isError) {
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

  const items = goalsQuery.data?.items ?? [];

  return (
    <section className="mx-auto max-w-7xl py-8">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onCreate();
        }}
      >
        <p className="text-sm text-muted">{t('chatLead')}</p>
        <TextField
          fullWidth
          name="raw_text"
          isDisabled={createMutation.isPending}
          value={draft}
          onChange={setDraft}
        >
          <Label className="sr-only">{t('createLabel')}</Label>
          <TextArea
            id="goal-raw-text"
            rows={2}
            placeholder={t('createPlaceholder')}
            maxLength={4000}
          />
        </TextField>
        <Button
          className="mt-3"
          type="submit"
          isPending={createMutation.isPending}
        >
          {createMutation.isPending ? t('creating') : t('chatSend')}
        </Button>
      </form>

      {items.length === 0 ? (
        <p className="mt-8 text-sm text-muted">{t('empty')}</p>
      ) : (
        <ul className="mt-8" aria-label={t('historyLabel')}>
          {items.map((goal) => (
            <li
              key={goal.id}
              className="flex items-center gap-4 border-b border-border"
            >
              <Link
                href={`/goals/${goal.id}`}
                className="flex min-w-0 flex-1 items-center justify-between gap-4 py-3 text-sm"
              >
                <span className="truncate">{goal.raw_text}</span>
                <span className="shrink-0 text-xs text-muted">
                  {statusLabel(goal.status)}
                </span>
              </Link>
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
            </li>
          ))}
        </ul>
      )}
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
