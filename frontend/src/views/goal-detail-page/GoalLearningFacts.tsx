'use client';

import { useState } from 'react';
import { useLocale, useTranslations } from 'next-intl';
import { GoalSyllabusTimeline } from '@/components/goal-syllabus';
import { Link, useRouter } from '@/i18n/navigation';
import {
  enterGoalClassroom,
  generateGoalSelfCheck,
  getGoalLearningRecords,
  retryGoalFeedback,
  saveGoalSelfCheck,
} from '@/lib/api/goals';
import { useApiErrorMessage } from '@/lib/api/use-api-error-message';
import { queryKeys } from '@/lib/query/keys';
import { goalSyllabusSchema } from '@/lib/schemas/goal-creation';
import type { GoalDetailResponse, LearningRecord } from '@/lib/schemas/goals';
import { ProjectPanel } from '@/views/project-panel';
import { Button, Checkbox } from '@heroui/react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

export function GoalLearningFacts({
  goalId,
  detail,
}: {
  goalId: string;
  detail: GoalDetailResponse;
}) {
  const t = useTranslations('goals');
  const locale = useLocale();
  const apiErrorMessage = useApiErrorMessage();
  const client = useQueryClient();
  const router = useRouter();
  const [extraRecords, setExtraRecords] = useState<LearningRecord[]>([]);
  const [extraCursor, setExtraCursor] = useState<string | null | undefined>();
  const [selected, setSelected] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const phase = detail.goal.goal_phase;
  const readonly =
    phase === 'completed' || phase === 'archived' || phase === 'deleted';
  const canStudy = phase === 'confirmed' || phase === 'studying';
  const checkedIds =
    selected ??
    detail.self_check.items
      .filter((item) => item.checked)
      .map((item) => item.id);
  const cursor =
    extraCursor === undefined
      ? detail.learning_records.next_cursor
      : extraCursor;
  const records = [
    ...detail.learning_records.items,
    ...extraRecords.filter(
      (item) =>
        !detail.learning_records.items.some(
          (first) => first.record_id === item.record_id
        )
    ),
  ];
  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: queryKeys.goal(goalId) }),
      client.invalidateQueries({ queryKey: queryKeys.goals }),
    ]);
  };
  const enter = useMutation({
    mutationFn: () => enterGoalClassroom(goalId),
    onSuccess: async () => {
      await refresh();
      router.push(`/goals/${goalId}/classroom`);
    },
    onError: (err) => setError(apiErrorMessage(err)),
  });
  const more = useMutation({
    mutationFn: () => getGoalLearningRecords(goalId, cursor),
    onSuccess: (page) => {
      setExtraRecords((prev) => [
        ...prev,
        ...page.items.filter(
          (item) => !prev.some((old) => old.record_id === item.record_id)
        ),
      ]);
      setExtraCursor(page.next_cursor);
    },
    onError: (err) => setError(apiErrorMessage(err)),
  });
  const generate = useMutation({
    mutationFn: () => generateGoalSelfCheck(goalId),
    onSuccess: refresh,
    onError: (err) => setError(apiErrorMessage(err)),
  });
  const save = useMutation({
    mutationFn: () =>
      saveGoalSelfCheck(goalId, detail.self_check.version!, checkedIds, true),
    onSuccess: async () => {
      setSelected(null);
      await refresh();
    },
    onError: (err) => setError(apiErrorMessage(err)),
  });
  const feedback = useMutation({
    mutationFn: (eventId: string) => retryGoalFeedback(goalId, eventId),
    onSuccess: refresh,
    onError: (err) => setError(apiErrorMessage(err)),
  });
  const syllabus = goalSyllabusSchema.safeParse(detail.syllabus);
  return (
    <div className="mt-6 grid gap-8">
      {readonly ? (
        <p className="rounded-2xl border border-border bg-surface p-4 text-sm text-muted">
          {phase === 'deleted'
            ? t('detailDeletedReadonly')
            : phase === 'archived'
              ? t('detailArchivedReadonly')
              : t('detailCompletedReadonly')}
        </p>
      ) : null}
      <section className="rounded-2xl border border-border p-5">
        <h2 className="text-lg font-semibold">{t('detailNextStep')}</h2>
        <p className="mt-2 text-sm text-muted">{detail.next_step}</p>
        {canStudy ? (
          <Button
            className="mt-4"
            isPending={enter.isPending}
            onPress={() => {
              setError(null);
              enter.mutate();
            }}
          >
            {t('enterClassroom')}
          </Button>
        ) : null}
        {phase === 'pending_confirmation' ? (
          <Link
            href={`/goals/create?goalId=${goalId}`}
            className="mt-4 inline-block font-medium text-accent"
          >
            {t('detailContinueCreation')}
          </Link>
        ) : null}
      </section>
      <section>
        <h2 className="text-lg font-semibold">{t('detailTitle')}</h2>
        {detail.confirmation_summary ? (
          <p className="mt-2 text-sm text-muted">
            {detail.confirmation_summary}
          </p>
        ) : null}
        <p className="mt-2 text-sm text-muted">
          {t('detailGenerationState', {
            state: detail.generation_status ?? '—',
          })}
        </p>
      </section>
      {syllabus.success ? (
        <GoalSyllabusTimeline syllabus={syllabus.data} showLessonScript />
      ) : detail.syllabus ? (
        <section>
          <h2 className="text-lg font-semibold">
            {t('detailSyllabus', { version: detail.syllabus.version })}
          </h2>
          <ol className="mt-4 grid gap-4">
            {[...detail.syllabus.nodes]
              .sort((a, b) => a.order - b.order)
              .map((node) => (
                <li
                  key={node.node_id}
                  className="rounded-2xl border border-border p-4"
                >
                  <h3 className="font-medium">
                    {node.order}. {node.title}
                  </h3>
                  {node.description ? (
                    <p className="mt-2 text-sm whitespace-pre-wrap">
                      {node.description}
                    </p>
                  ) : null}
                  {node.lesson_script ? (
                    <p className="mt-2 text-sm whitespace-pre-wrap text-muted">
                      {node.lesson_script}
                    </p>
                  ) : null}
                </li>
              ))}
          </ol>
        </section>
      ) : null}
      <section>
        <h2 className="text-lg font-semibold">{t('detailProgress')}</h2>
        <p className="mt-2 text-sm text-muted">
          {t('detailProgressCount', {
            done: detail.progress.done,
            total: detail.progress.total,
            percent: detail.progress.percent,
          })}
        </p>
        <p className="mt-2 text-sm text-muted">{t('detailProgressHint')}</p>
      </section>
      <section>
        <h2 className="text-lg font-semibold">{t('projectTitle')}</h2>
        <p className="mt-2 text-sm text-muted">
          {detail.project?.passed
            ? t('detailProjectPassed')
            : t('detailProjectPending')}
        </p>
        {canStudy ? <ProjectPanel goalId={goalId} enabled /> : null}
      </section>
      <section>
        <h2 className="text-lg font-semibold">{t('detailSelfCheck')}</h2>
        {detail.self_check.items.length === 0 ? (
          <>
            <p className="mt-3 text-sm text-muted">
              {t('detailSelfCheckEmpty')}
            </p>
            {canStudy ? (
              <Button
                className="mt-4"
                variant="secondary"
                isPending={generate.isPending}
                onPress={() => {
                  setError(null);
                  generate.mutate();
                }}
              >
                {t('detailGenerateSelfCheck')}
              </Button>
            ) : null}
          </>
        ) : (
          <>
            <ul className="mt-3 grid gap-3">
              {detail.self_check.items.map((item) => (
                <li key={item.id}>
                  <Checkbox
                    isSelected={checkedIds.includes(item.id)}
                    isDisabled={
                      readonly ||
                      save.isPending ||
                      detail.self_check.all_submitted
                    }
                    onChange={(value) =>
                      setSelected(
                        value
                          ? [...checkedIds, item.id]
                          : checkedIds.filter((id) => id !== item.id)
                      )
                    }
                  >
                    <Checkbox.Content>
                      <Checkbox.Control>
                        <Checkbox.Indicator />
                      </Checkbox.Control>
                      {item.text}
                    </Checkbox.Content>
                  </Checkbox>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-sm text-muted">
              {detail.self_check.all_submitted
                ? t('detailSelfCheckSubmitted')
                : t('detailSelfCheckUnsubmitted')}
            </p>
            {canStudy && !detail.self_check.all_submitted ? (
              <Button
                className="mt-4"
                isPending={save.isPending}
                isDisabled={
                  checkedIds.length !== detail.self_check.items.length
                }
                onPress={() => {
                  setError(null);
                  save.mutate();
                }}
              >
                {t('detailSubmitSelfCheck')}
              </Button>
            ) : null}
          </>
        )}
      </section>
      <section>
        <h2 className="text-lg font-semibold">{t('detailLearningRecords')}</h2>
        {records.length === 0 ? (
          <p className="mt-3 text-sm text-muted">{t('detailRecordsEmpty')}</p>
        ) : (
          <ol className="mt-3 grid gap-5">
            {records.map((record) => (
              <li
                key={record.record_id}
                className="rounded-2xl border border-border p-4"
              >
                <time
                  className="text-xs text-muted"
                  dateTime={record.occurred_at}
                >
                  {new Intl.DateTimeFormat(locale, {
                    dateStyle: 'medium',
                    timeStyle: 'short',
                  }).format(new Date(record.occurred_at))}
                </time>
                <p className="mt-2 text-sm">
                  {record.node_title ??
                    detail.syllabus?.nodes.find(
                      (node) => node.node_id === record.node_id
                    )?.title ??
                    record.node_id ??
                    t('detailGoalRecord')}{' '}
                  · {record.action ?? record.event_type}
                </p>
                <p className="mt-2 text-sm whitespace-pre-wrap">
                  {record.result ?? record.summary}
                </p>
                {record.feedback?.summary ? (
                  <div className="mt-3 rounded-xl bg-surface p-3">
                    <h3 className="text-sm font-medium">
                      {t('detailFeedback')}
                    </h3>
                    <p className="mt-2 text-sm whitespace-pre-wrap">
                      {record.feedback.summary}
                    </p>
                    {record.feedback.next_step ? (
                      <p className="mt-2 text-sm text-muted">
                        {record.feedback.next_step}
                      </p>
                    ) : null}
                  </div>
                ) : (
                  <p className="mt-3 text-sm text-muted">
                    {record.feedback?.status === 'failed'
                      ? t('detailFeedbackFailed')
                      : t('detailFeedbackPending')}
                  </p>
                )}
                {!readonly &&
                record.feedback?.status === 'failed' &&
                record.event_id ? (
                  <Button
                    className="mt-2"
                    size="sm"
                    variant="secondary"
                    isPending={feedback.isPending}
                    onPress={() => feedback.mutate(record.event_id!)}
                  >
                    {t('retry')}
                  </Button>
                ) : null}
              </li>
            ))}
          </ol>
        )}
        {cursor ? (
          <Button
            className="mt-4"
            variant="secondary"
            isPending={more.isPending}
            onPress={() => {
              setError(null);
              more.mutate();
            }}
          >
            {t('list.loadMore')}
          </Button>
        ) : null}
      </section>
      {detail.legacy_completion_unverified ? (
        <p className="text-sm text-muted">{t('detailLegacyCompletion')}</p>
      ) : null}
      {error ? (
        <p className="text-sm text-danger" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
