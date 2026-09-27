import { Suspense } from 'react';
import { GoalsDashboard } from '@/views';
import { Shell } from '@/views/shell';

export default function Goals() {
  return (
    <Shell>
      <Suspense
        fallback={<section className="py-16" aria-busy="true" role="status" />}
      >
        <GoalsDashboard />
      </Suspense>
    </Shell>
  );
}
