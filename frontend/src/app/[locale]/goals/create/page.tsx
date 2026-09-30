import { Suspense } from 'react';
import { GoalCreatePage } from '@/views/goal-create-page';
import { Shell } from '@/views/shell';

export default function Goals() {
  return (
    <Shell>
      <Suspense
        fallback={<section className="py-16" aria-busy="true" role="status" />}
      >
        <GoalCreatePage />
      </Suspense>
    </Shell>
  );
}
