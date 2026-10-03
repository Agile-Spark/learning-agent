'use client';

import { useTranslations } from 'next-intl';
import { Timeline } from '@/components/time-line';
import type { GoalSyllabus } from '@/lib/schemas/goal-creation';
import { CirclePlus } from '@gravity-ui/icons';

type Props = {
  syllabus: GoalSyllabus;
  showLessonScript?: boolean;
};

export function GoalSyllabusTimeline({
  syllabus,
  showLessonScript = false,
}: Props) {
  const t = useTranslations('goals.syllabus');
  const nodes = [...syllabus.nodes].sort(
    (left, right) => left.order - right.order
  );

  return (
    <section aria-label={t('timelineLabel', { version: syllabus.version })}>
      <p className="text-sm text-muted">
        {t('version', { version: syllabus.version })}
      </p>
      <h3 className="mt-2 text-lg font-semibold">{syllabus.title}</h3>
      <p className="mt-2 mb-6 text-sm whitespace-pre-wrap">{syllabus.goal}</p>
      <Timeline>
        {nodes.map((node) => (
          <Timeline.Item key={node.node_id} status={'success'}>
            <Timeline.Rail>
              <Timeline.Marker>
                <CirclePlus />
              </Timeline.Marker>
              <Timeline.Connector />
            </Timeline.Rail>
            <Timeline.Content>
              <article className="min-w-0 rounded-2xl border border-border bg-surface p-4">
                <h4 className="font-semibold">
                  {t('node', { order: node.order, title: node.title })}
                </h4>
                <p className="mt-2 text-sm whitespace-pre-wrap">
                  {node.description}
                </p>
                <p className="mt-2 text-sm text-muted">
                  {t('minutes', { minutes: node.suggested_learning_time })} ·{' '}
                  {t(`difficulty.${node.difficulty}`)}
                </p>
                <h5 className="mt-3 text-sm font-medium">
                  {t('knowledgePoints')}
                </h5>
                <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
                  {node.knowledge_points.map((point) => (
                    <li key={point.name}>
                      <span className="font-medium">{point.name}</span>：
                      {point.description}
                    </li>
                  ))}
                </ul>
                {showLessonScript ? (
                  <p className="mt-3 text-sm whitespace-pre-wrap">
                    {node.lesson_script}
                  </p>
                ) : null}
              </article>
            </Timeline.Content>
          </Timeline.Item>
        ))}
      </Timeline>
      <div className="mt-5 rounded-2xl border border-border bg-surface p-4">
        <h4 className="font-semibold">{t('project')}</h4>
        <p className="mt-2 text-sm whitespace-pre-wrap">
          {syllabus.completion_project}
        </p>
      </div>
    </section>
  );
}
