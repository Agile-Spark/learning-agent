import { GoalDetailPage } from '@/components/goals/goal-detail-page';
import { Shell } from '@/components/shell';

type Props = {
  params: Promise<{ goalId: string }>;
};

export default async function GoalDetail({ params }: Props) {
  const { goalId } = await params;
  return (
    <Shell>
      <GoalDetailPage goalId={goalId} />
    </Shell>
  );
}
